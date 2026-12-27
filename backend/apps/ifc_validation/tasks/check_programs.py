import os
import sys
import json
import shutil
import subprocess
import psutil
from typing import List, Optional
from dataclasses import dataclass

# pip install filetype
import filetype
from filetype.types import archive

from apps.ifc_validation_models.settings import TASK_TIMEOUT_LIMIT
from apps.ifc_validation_models.models import ValidationTask
from core.settings import MAX_FILE_SIZE_IN_MB, MAX_OUTCOMES_PER_RULE

from .logger import logger
from .context import TaskContext

@dataclass
class proc_output:
    returncode : int
    stdout : str
    stderr : str
    args: List[str]
    peak_rss_kb : Optional[int] = None
    min_mem_available_kb : Optional[int] = None


def _read_proc_kb(path, field):
    # read a "<field>:  <n> kB" line from a /proc file (Linux only)
    try:
        with open(path) as f:
            for line in f:
                if line.startswith(field + ":"):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def _read_peak_rss_kb(pid):
    # summed over the process tree: gherkin spawns behave as a nested child, so the
    # direct child is only a thin orchestrator while behave holds the parsed model
    total = _read_proc_kb(f"/proc/{pid}/status", "VmHWM")
    if total is None:
        return None
    try:
        for child in psutil.Process(pid).children(recursive=True):
            hwm = _read_proc_kb(f"/proc/{child.pid}/status", "VmHWM")
            if hwm:
                total += hwm
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return total


def run_subprocess_wait(*popen_args, check=False, **popen_kwargs):
    process = subprocess.Popen(*popen_args, **popen_kwargs)
    out_chunks, err_chunks = [], []
    peak_rss_kb = None
    min_mem_available_kb = None
    try:
        while True:
            try:
                stdout, stderr = process.communicate(timeout=0.2)
                out_chunks.append(stdout or "")
                err_chunks.append(stderr or "")
                break
            except subprocess.TimeoutExpired:
                # keep looping; you can also check your own stop conditions here
                # tree sum is not monotonic (children exit), so keep the max
                sample = _read_peak_rss_kb(process.pid)
                if sample is not None:
                    peak_rss_kb = sample if peak_rss_kb is None else max(peak_rss_kb, sample)
                # lowest MemAvailable seen = tightest moment during this run
                mem_available = _read_proc_kb("/proc/meminfo", "MemAvailable")
                if mem_available is not None:
                    min_mem_available_kb = mem_available if min_mem_available_kb is None else min(min_mem_available_kb, mem_available)
                continue
    except BaseException as e:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        raise
    retcode = process.returncode
    stdout, stderr = "".join(out_chunks), "".join(err_chunks)
    if retcode is not None and retcode < 0:
        # killed by a signal; -9 (SIGKILL) usually means the container hit its
        # memory limit and the kernel OOM-killed this subprocess. Without this
        # line such deaths are indistinguishable from ordinary failures.
        logger.warning(f"Subprocess was killed by signal {-retcode} (likely OOM if 9); "
                       f"peak RSS before death: {peak_rss_kb} kB")
    if check and retcode != 0:
        raise subprocess.CalledProcessError(retcode, popen_args[0], output=stdout, stderr=stderr)
    return proc_output(retcode, stdout, stderr, popen_args[0] if popen_args else [], peak_rss_kb, min_mem_available_kb)


checks_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "checks"))


def check_syntax(context:TaskContext):
    proc = run_subprocess(context.task, [sys.executable, "-m", "ifcopenshell.simple_spf", "--json", context.file_path ])
    output = proc.stdout 
    error_output = proc.stderr
    success = (len(list(filter(None, output.split("\n")))) == 0) and len(error_output) == 0
    context.result = {
        'output': proc.stdout, 
        'error_output': proc.stderr, 
        'success': success
    }
    return context


def check_header_syntax(context:TaskContext):
    proc = run_subprocess(context.task, [sys.executable, "-m", "ifcopenshell.simple_spf", "--json", "--only-header", context.file_path])
    output = proc.stdout 
    error_output = proc.stderr
    success = (len(list(filter(None, output.split("\n")))) == 0) and len(error_output) == 0
    context.result = {
        'output': proc.stdout, 
        'error_output': proc.stderr, 
        'success': success
    }
    return context


def is_schema_error(line):
    try:
        json.loads(line)
    except ValueError:
        return False 
    return True


def check_schema(context:TaskContext):
    proc = run_subprocess(
        task = context.task, 
        command = [sys.executable, "-m", "ifcopenshell.validate", "--json", "--rules", "--fields", "--recursion-limit", "10000", context.file_path]
    )
    # 0 = no issues, 1 = issues found. On a crash 'ifcopenshell.validate' exits with -1, which
    # arrives here as 255: then nothing is known about the file, so the task must fail.
    if proc.returncode not in (0, 1):
        check_proc_success_or_fail(proc, context.task)
    output = list(filter(is_schema_error, proc.stdout.split("\n")))
    success = proc.returncode == 0
    valid = len(output) == 0
    
    context.result =  {
        'output': output,
        'success': success, 
        'valid': valid
    }
    return context
    
    
def check_header(context:TaskContext):
    proc = run_subprocess(
        task=context.task,
        command=[sys.executable, os.path.join(checks_dir, "header_policy", "validate_header.py"), context.file_path] 
    )
    header_validation = {}
    for line in proc.stdout.splitlines():
        try:
            header_validation = json.loads(line)
        except json.JSONDecodeError:
            continue 
    context.result = header_validation
    return context


def check_magic_and_clamav(context:TaskContext):
    result = {}
    ty = filetype.guess(context.file_path)
    if type(ty) in (type(None), archive.Zip):
        # happy path, continue - some support for zipbombs
        clamscan = shutil.which('clamscan')
        clamdscan = shutil.which('clamdscan')
        scanner = clamdscan if clamdscan else clamscan

        if scanner:
            logger.info(f"Using ClamAV scanner: {scanner}")
            proc = run_subprocess(
                task=context.task,
                command=[
                    scanner, 
                    '--stdout', 
                    '' if (scanner == clamdscan) else '--alert-exceeds-max', 
                    '' if (scanner == clamdscan) else '--max-recursion=2', 
                    '' if (scanner == clamdscan) else '--max-files=10', 
                    '' if (scanner == clamdscan) else '--max-scansize=256M', 
                    '' if (scanner == clamdscan) else f'--max-filesize={MAX_FILE_SIZE_IN_MB}M', 
                    context.file_path] 
            )
            if proc.returncode == 1:
                # rc 1 = virus found
                result = {
                    'invalid': f'suspicious file\n\n{proc.stdout}\n{proc.stderr}'
                }
            elif proc.returncode != 0:
                # rc >= 2 = scanner failure (e.g. clamd down): fail the task and leave
                # the file alone; a broken scanner is not an infected file
                result = {
                    'error': f'scanner error (rc={proc.returncode})\n\n{proc.stdout}\n{proc.stderr}'
                }
            else:
                result = {
                    'valid': 'unknown type' if ty is None else ty.mime
                }
        else:
            logger.warning('WARNING: neither clamscan nor clamdscan are installed')
            result = {
                    'warn': f'clamscan/clamdscan not installed; could not assess file: {context.file_path}'
                }
    else:
        try:
            mime = ty.mime
        except:
            mime = 'unknown mime type'
        result = {
            'invalid': mime
        }
    if 'invalid' in result:
        # we do not unlink() the file because it would create DB issues
        # when a file with the exact same name is reuploaded and it is not made unique.
        with open(context.file_path, 'w'):
            pass
        logger.warning(f'File contents of {context.file_path} has been removed.')
        # os.remove(context.file_path)
        # logger.warning(f'File {context.file_path} has been removed.')
        
    context.result = {
        "success": 'warn' not in result and 'error' not in result,
        "valid": 'invalid' not in result,
        'output': next(iter(result.values())),
    }
    return context


def check_digital_signatures(context:TaskContext):
    proc = run_subprocess(
        task=context.task,
        command=[sys.executable, os.path.join(checks_dir, "signatures", "check_signatures.py"), context.file_path] 
    )
    # the script only exits with another code than 0 when it crashes
    check_proc_success_or_fail(proc, context.task)
    output = list(map(json.loads, filter(None, map(lambda s: s.strip(), proc.stdout.split("\n")))))
    success = proc.returncode == 0
    valid = all(m['signature'] != "invalid" for m in output)
    
    context.result = {
        'output': output, 
        'success': success, 
        'valid': valid
    }
    return context  


def check_bsdd(context:TaskContext):
    proc = run_subprocess(
        task=context.task, 
        command=[sys.executable, os.path.join(checks_dir, "check_bsdd.py"), "-file-name", context.file_path, "--task-id", str(context.task.id) ]
    )
    raw_output = check_proc_success_or_fail(proc, context.task) 
    logger.info(f'Output for {context.config.type}: {raw_output}')
    context.result = raw_output
    return context


def check_prerequisites(context:TaskContext):
    proc = run_subprocess(
        task=context.task, 
        command = [
            sys.executable, 
            os.path.join(checks_dir, "check_gherkin.py"),
            "--file-name", context.file_path, 
            "--task-id", str(context.task.id), 
            "--rule-type", "CRITICAL",
            "--max-outcomes", str(MAX_OUTCOMES_PER_RULE),
            "--purepythonparser",
        ]
    )
    raw_output = check_proc_success_or_fail(proc, context.task)
    context.result = raw_output
    return context


def check_normative_ia(context:TaskContext):
    proc = run_subprocess(
        task=context.task, 
        command = [
            sys.executable, 
            os.path.join(checks_dir, "check_gherkin.py"),
            "--file-name", context.file_path, 
            "--task-id", str(context.task.id), 
            "--rule-type", "IMPLEMENTER_AGREEMENT",
            "--max-outcomes", str(MAX_OUTCOMES_PER_RULE),
        ]
    )
    raw_output = check_proc_success_or_fail(proc, context.task)
    context.result = raw_output
    return context


def check_normative_ip(context:TaskContext):
    proc = run_subprocess(
        task=context.task, 
        command = [
            sys.executable, 
            os.path.join(checks_dir, "check_gherkin.py"),
            "--file-name", context.file_path, 
            "--task-id", str(context.task.id), 
            "--rule-type", "INFORMAL_PROPOSITION",
            "--max-outcomes", str(MAX_OUTCOMES_PER_RULE),
        ]
    )
    raw_output = check_proc_success_or_fail(proc, context.task)
    context.result = raw_output
    return context


def check_industry_practices(context:TaskContext):
    proc = run_subprocess(
        task=context.task, 
        command = [
            sys.executable, 
            os.path.join(checks_dir, "check_gherkin.py"),
            "--file-name", context.file_path, 
            "--task-id", str(context.task.id), 
            "--rule-type", "INDUSTRY_PRACTICE",
            "--max-outcomes", str(MAX_OUTCOMES_PER_RULE),
        ]
    )
    raw_output = check_proc_success_or_fail(proc, context.task)
    context.result = raw_output
    return context


def check_instance_completion(context:TaskContext):
    return context


def check_proc_success_or_fail(proc, task):
    if proc.returncode is not None and proc.returncode != 0:
        error_message = (
            f"Subprocess failed with exit code {proc.returncode}\n"
            f"{proc.stdout}\n{proc.stderr}"
        )
        task.mark_as_failed(error_message)
        raise RuntimeError(error_message)
    return proc.stdout


def run_subprocess(
    task: ValidationTask,
    command: List[str],
) -> proc_output:
    logger.debug(f'Command for {task.type}: {" ".join(command)}')
    task.set_process_details(None, command)
    try:
        proc = run_subprocess_wait(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env= os.environ.copy()
        )
        logger.info(f'test run task task name {task.type}, task value : {task}')
        if proc.peak_rss_kb is not None:
            logger.info(
                f'Peak RSS for {task.type} subprocess (task #{task.id}): {proc.peak_rss_kb} kB '
                f'(min MemAvailable during run: {proc.min_mem_available_kb} kB, '
                f'worker RSS: {_read_proc_kb("/proc/self/status", "VmRSS")} kB)'
            )
        return proc
    
    except Exception as err:
        logger.exception(f"{type(err).__name__} in task {task.id} : {task.type}")
        task.mark_as_failed(str(err))
        raise type(err)(f"Unknown error during validation task {task.id}: {task.type}") from err
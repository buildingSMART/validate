import json
import subprocess
import sys
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TransactionTestCase

from apps.ifc_validation_models.models import ValidationRequest, ValidationTask, set_user_context

from ..tasks.check_programs import check_digital_signatures, check_schema, proc_output
from ..tasks.configs import task_registry
from ..tasks.context import TaskContext
from ..tasks.processing.schema import process_schema


class CheckExitCodeTestCase(TransactionTestCase):
    """A check program that crashes must fail its task, never pass the file."""

    def run_check(self, check, task_type, returncode, stdout=''):
        user, _ = User.objects.get_or_create(id=1, defaults={'username': 'SYSTEM', 'is_active': True})
        set_user_context(user)
        request = ValidationRequest.objects.create(file_name='valid_file.ifc', file='valid_file.ifc', size=280)
        task = ValidationTask.objects.create(request=request, type=task_type)
        proc = proc_output(returncode=returncode, stdout=stdout, stderr='Unhandled exception: test', args=[])
        context = TaskContext(config=task_registry[task_type], request=request, task=task, file_path='')
        with patch('apps.ifc_validation.tasks.check_programs.run_subprocess', return_value=proc):
            return task, check(context)

    def test_a_crash_of_ifcopenshell_validate_fails_the_schema_task(self):
        # 'ifcopenshell.validate' exits with -1 on an unhandled exception; the process reports 255
        returncode = subprocess.run([sys.executable, '-c', 'import sys; sys.exit(-1)']).returncode
        self.assertEqual(returncode, 255)
        with self.assertRaises(RuntimeError):
            self.run_check(check_schema, ValidationTask.Type.SCHEMA, returncode)
        task = ValidationTask.objects.get(type=ValidationTask.Type.SCHEMA)
        self.assertEqual(task.status, ValidationTask.Status.FAILED)
        self.assertIn('exit code 255', task.status_reason)

    def test_exit_code_1_is_an_invalid_file(self):
        error = json.dumps({'level': 'error', 'type': 'schema', 'attribute': 'IfcWall.Name', 'message': 'test'})
        task, context = self.run_check(check_schema, ValidationTask.Type.SCHEMA, 1, stdout=error + '\n')
        self.assertEqual((context.result['success'], context.result['valid']), (False, False))
        self.assertEqual(process_schema(context), "'ifcopenshell.validate' returned 1 errors.")

    def test_exit_code_0_is_a_valid_file(self):
        task, context = self.run_check(check_schema, ValidationTask.Type.SCHEMA, 0, stdout='No validation issues found.\n')
        self.assertEqual((context.result['success'], context.result['valid']), (True, True))
        self.assertEqual(process_schema(context), 'No IFC schema errors.')

    def test_a_crash_of_the_signature_check_fails_its_task(self):
        # an unhandled exception in a Python script exits with 1
        with self.assertRaises(RuntimeError):
            self.run_check(check_digital_signatures, ValidationTask.Type.DIGITAL_SIGNATURES, 1)
        task = ValidationTask.objects.get(type=ValidationTask.Type.DIGITAL_SIGNATURES)
        self.assertEqual(task.status, ValidationTask.Status.FAILED)

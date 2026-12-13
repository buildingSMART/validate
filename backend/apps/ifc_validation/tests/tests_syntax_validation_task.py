import json

from django.test import TransactionTestCase
from django.contrib.auth.models import User

from apps.ifc_validation_models.models import *

from ..tasks import syntax_validation_subtask
from ..tasks.configs import task_registry
from ..tasks.context import TaskContext
from ..tasks.processing.syntax import process_syntax

class SyntaxValidationTaskTestCase(TransactionTestCase):

    def set_user_context():
        user, _ = User.objects.get_or_create(id=1, defaults={'username': 'SYSTEM', 'is_active': True})
        set_user_context(user)

    def test_syntax_validation_task_creates_passed_validation_outcome(self):

        SyntaxValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='valid_file.ifc',
            file='valid_file.ifc', 
            size=280
        )
        request.mark_as_initiated()

        syntax_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'}, 
            id=request.id, 
            file_name=request.file_name
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertIsNotNone(outcomes)
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes.first().severity, ValidationOutcome.OutcomeSeverity.PASSED)
        self.assertEqual(outcomes.first().outcome_code, ValidationOutcome.ValidationOutcomeCode.PASSED)
        self.assertEqual(outcomes.first().observed, None)

    def test_syntax_validation_task_creates_error_validation_outcome(self):

        SyntaxValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='invalid_file.ifc',
            file='invalid_file.ifc', 
            size=7
        )
        request.mark_as_initiated()

        syntax_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'}, 
            id=request.id, 
            file_name=request.file_name
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertIsNotNone(outcomes)
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes.first().severity, ValidationOutcome.OutcomeSeverity.ERROR)
        self.assertEqual(outcomes.first().outcome_code, ValidationOutcome.ValidationOutcomeCode.SYNTAX_ERROR)
        self.assertTrue('On line 1 column 1' in outcomes.first().observed)
    
    
    def test_syntax_validation_task_creates_error_for_utf8_bom(self):
        SyntaxValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='invalid_utf8_with_bom.ifc',
            file='invalid_utf8_with_bom.ifc',
            size=os.path.getsize('apps/ifc_validation/fixtures/invalid_utf8_with_bom.ifc'),
        )
        request.mark_as_initiated()

        syntax_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'},
            id=request.id,
            file_name=request.file_name,
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes.first().severity, ValidationOutcome.OutcomeSeverity.ERROR)
        self.assertEqual(outcomes.first().outcome_code, ValidationOutcome.ValidationOutcomeCode.SYNTAX_ERROR)
        self.assertIn("On line 1 column 1", outcomes.first().observed)
        self.assertIn("character", outcomes.first().observed.lower())


    def test_determine_aggregate_status_for_multiple_outcomes(self):

        # test cases
        SyntaxValidationTaskTestCase.set_user_context()
        TEST_CASES = [
            {
                'input': [
                    ValidationOutcome.OutcomeSeverity.NOT_APPLICABLE, 
                    ValidationOutcome.OutcomeSeverity.NOT_APPLICABLE, 
                    ValidationOutcome.OutcomeSeverity.EXECUTED
                ], 
                'output': Model.Status.VALID
            },
            {
                'input': [
                    ValidationOutcome.OutcomeSeverity.EXECUTED, 
                    ValidationOutcome.OutcomeSeverity.PASSED, 
                    ValidationOutcome.OutcomeSeverity.EXECUTED
                ], 
                'output': Model.Status.VALID
            },
            {
                'input': [
                    ValidationOutcome.OutcomeSeverity.NOT_APPLICABLE, 
                    ValidationOutcome.OutcomeSeverity.WARNING,
                    ValidationOutcome.OutcomeSeverity.PASSED, 
                    ValidationOutcome.OutcomeSeverity.EXECUTED
                ], 
                'output': Model.Status.WARNING
            },
            {
                'input': [
                    ValidationOutcome.OutcomeSeverity.WARNING, 
                    ValidationOutcome.OutcomeSeverity.PASSED, 
                    ValidationOutcome.OutcomeSeverity.ERROR
                ], 
                'output': Model.Status.INVALID
            },
            {
                'input': [],
                'output': Model.Status.NOT_VALIDATED
            }
        ]

        # arrange
        request = ValidationRequest.objects.create(
            file_name='abc.ifc',
            file='abc.ifc', 
            size=0
        )
        request.mark_as_initiated()

        for test_case in TEST_CASES:

            task = ValidationTask.objects.create(request=request)

            for severity in test_case['input']:
                ValidationOutcome.objects.create(validation_task=task, severity=severity)

            # act
            final_status = task.determine_aggregate_status()

            # assert
            self.assertEqual(final_status, test_case['output'])

    def test_long_syntax_message_is_stored_within_the_size_limit(self):

        SyntaxValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='valid_file.ifc',
            file='valid_file.ifc',
            size=280
        )
        task = ValidationTask.objects.create(request=request, type=ValidationTask.Type.SYNTAX)

        # a file without line breaks: the message quotes the whole line, and a caret line as long
        source_line = '00008 | ' + '#1=IFCCARTESIANPOINT((0.,0.,1.));' * 20000
        message = (f"On line 8 column 660001:\nUnexpected semicolon (';')\nExpecting one of COMMA RPAR\n"
                   f"{source_line}\n{' ' * 660008}^")
        reason = process_syntax(TaskContext(
            config=task_registry[ValidationTask.Type.SYNTAX], request=request, task=task, file_path='',
            result={'output': json.dumps([{'message': message}]), 'error_output': '', 'success': False},
        ))

        outcome = ValidationOutcome.objects.get(validation_task=task)
        marker = f'… [shortened when stored: {len(message):,} characters]'
        self.assertEqual(outcome.observed, message[:4000 - len(marker)] + marker)
        self.assertEqual(outcome.outcome_code, ValidationOutcome.ValidationOutcomeCode.SYNTAX_ERROR)
        # the status text of the task repeats the console output
        self.assertTrue(reason.startswith('Found IFC syntax errors:'))
        self.assertLessEqual(len(reason), 4000)
        self.assertRegex(reason, r'… \[shortened when stored: [\d,]+ characters\]$')

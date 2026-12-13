import json

from django.test import TransactionTestCase
from django.contrib.auth.models import User

from apps.ifc_validation_models.models import *

from ..tasks import schema_validation_subtask
from ..tasks.configs import task_registry
from ..tasks.context import TaskContext
from ..tasks.processing.schema import process_schema

class SchemaValidationTaskTestCase(TransactionTestCase):

    def set_user_context():
        user, _ = User.objects.get_or_create(id=1, defaults={'username': 'SYSTEM', 'is_active': True})
        set_user_context(user)

    def test_schema_validation_task_creates_passed_validation_outcome(self):

        SchemaValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='valid_file.ifc',
            file='valid_file.ifc', 
            size=280
        )
        request.mark_as_initiated()

        schema_validation_subtask(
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

    def test_schema_validation_task_creates_error_validation_outcomes(self):

        SchemaValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='fail-alb005-scenario01-STATION_without_position.ifc',
            file='fail-alb005-scenario01-STATION_without_position.ifc', 
            size=1682
        )
        request.mark_as_initiated()

        schema_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'}, 
            id=request.id, 
            file_name=request.file_name
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertIsNotNone(outcomes)
        self.assertEqual(len(outcomes), 4)
        for outcome in outcomes:
            self.assertEqual(outcome.severity, ValidationOutcome.OutcomeSeverity.ERROR)
            self.assertEqual(outcome.outcome_code, ValidationOutcome.ValidationOutcomeCode.SCHEMA_ERROR)        
            self.assertTrue('Violated by:' in outcome.observed)
            self.assertTrue('On instance:' in outcome.observed)

    def test_schema_validation_task_creates_error_validation_outcome(self):

        SchemaValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='invalid_version.ifc',
            file='invalid_version.ifc', 
            size=281
        )
        request.mark_as_initiated()

        schema_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'}, 
            id=request.id, 
            file_name=request.file_name
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertIsNotNone(outcomes)
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes.first().severity, ValidationOutcome.OutcomeSeverity.ERROR)
        self.assertEqual(outcomes.first().outcome_code, ValidationOutcome.ValidationOutcomeCode.SCHEMA_ERROR)
        self.assertEqual(outcomes.first().observed, 'Unsupported schema: ifc99')

    def test_schema_validation_task_creates_error_validation_outcomes(self):

        SchemaValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='pass-ifc001-IFC4.ifc',
            file='pass-ifc001-IFC4.ifc', 
            size=1254
        )
        request.mark_as_initiated()

        schema_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'}, 
            id=request.id, 
            file_name=request.file_name
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertIsNotNone(outcomes)
        self.assertEqual(len(outcomes), 1)
        for outcome in outcomes:
            self.assertEqual(outcome.severity, ValidationOutcome.OutcomeSeverity.ERROR)
            self.assertEqual(outcome.outcome_code, ValidationOutcome.ValidationOutcomeCode.SCHEMA_ERROR)

    def test_schema_validation_task_creates_error_validation_outcomes_2(self):

        SchemaValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='pass_reverse_comment.ifc',
            file='pass_reverse_comment.ifc', 
            size=1166
        )
        request.mark_as_initiated()

        schema_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'}, 
            id=request.id, 
            file_name=request.file_name
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertIsNotNone(outcomes)
        self.assertEqual(len(outcomes), 5)
        for outcome in outcomes:
            self.assertEqual(outcome.severity, ValidationOutcome.OutcomeSeverity.ERROR)
            self.assertEqual(outcome.outcome_code, ValidationOutcome.ValidationOutcomeCode.SCHEMA_ERROR)

    def test_schema_validation_task_creates_error_validation_outcomes_3(self):

        SchemaValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='fail-als015-scenario01-long_last_segment.ifc',
            file='fail-als015-scenario01-long_last_segment.ifc', 
            size=30485
        )
        request.mark_as_initiated()

        schema_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'}, 
            id=request.id, 
            file_name=request.file_name
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertIsNotNone(outcomes)
        self.assertEqual(len(outcomes), 11)
        for outcome in outcomes:
            self.assertEqual(outcome.severity, ValidationOutcome.OutcomeSeverity.ERROR)
            self.assertEqual(outcome.outcome_code, ValidationOutcome.ValidationOutcomeCode.SCHEMA_ERROR)

    def test_schema_validation_task_creates_error_validation_outcomes_4(self):

        SchemaValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='fail-als015-scenario01-long_last_segment.ifc',
            file='fail-als015-scenario01-long_last_segment.ifc', 
            size=30485
        )
        request.mark_as_initiated()

        schema_validation_subtask(
            prev_result={'is_valid': True, 'reason': 'test'}, 
            id=request.id, 
            file_name=request.file_name
        )

        outcomes = ValidationOutcome.objects.filter(validation_task__request_id=request.id)
        self.assertIsNotNone(outcomes)
        self.assertEqual(len(outcomes), 11)
        for outcome in outcomes:
            self.assertEqual(outcome.severity, ValidationOutcome.OutcomeSeverity.ERROR)
            self.assertEqual(outcome.outcome_code, ValidationOutcome.ValidationOutcomeCode.SCHEMA_ERROR)

    def test_long_schema_message_is_stored_within_the_size_limit(self):

        SchemaValidationTaskTestCase.set_user_context()
        request = ValidationRequest.objects.create(
            file_name='valid_file.ifc',
            file='valid_file.ifc',
            size=280
        )
        task = ValidationTask.objects.create(request=request, type=ValidationTask.Type.SCHEMA)

        # more than 50 KB: 'ifcopenshell.validate' writes out every item of a large aggregate
        long_message = (
            'With inverse:\n    ContainedInStructure : SET [0:1] OF IfcRelContainedInSpatialStructure FOR RelatedElements\n'
            'Value:\n    [\n      1. #9999=IfcRelContainedInSpatialStructure(\'2PhOp9MsDAcfvRIRc4a0XY\',$,$,$,('
            + ','.join(f'#{i}' for i in range(10, 9010)) + '),#3)\n    ]\n\nOn instance:\n    #10=IfcWall()'
        )
        self.assertGreater(len(long_message), 50_000)
        short_message = 'Unsupported schema: ifc99'
        output = [
            json.dumps({'level': 'error', 'type': 'schema', 'attribute': 'IfcWall.ContainedInStructure',
                        'instance': {'id': 10, 'type': 'IfcWall'}, 'message': long_message}),
            json.dumps({'level': 'error', 'type': 'schema', 'message': short_message}),
        ]
        process_schema(TaskContext(
            config=task_registry[ValidationTask.Type.SCHEMA], request=request, task=task, file_path='',
            result={'output': output, 'success': True, 'valid': False},
        ))

        long, short = ValidationOutcome.objects.filter(validation_task=task).order_by('id')
        self.assertEqual(long.observed, long_message[:4000] + f'… [shortened when stored: {len(long_message):,} characters]')
        self.assertLessEqual(len(long.observed), 4000 + 60)
        self.assertEqual(long.instance.stepfile_id, 10)
        self.assertEqual(json.loads(long.feature), {'type': 'schema', 'attribute': 'IfcWall.ContainedInStructure'})
        self.assertEqual(short.observed, short_message)

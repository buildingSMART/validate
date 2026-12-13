import json
from collections import Counter
from django.db import transaction 

from core.settings import DJANGO_DB_BULK_CREATE_BATCH_SIZE, SCHEMA_MAX_OUTCOMES_PER_GROUP

from apps.ifc_validation_models.models import ModelInstance, Model, ValidationOutcome
from .. import TaskContext, logger, with_model


def process_schema(context:TaskContext):
    output, success, valid = (context.result.get(k) for k in ("output", "success", "valid"))

    with with_model(context.request.id) as model:

        if valid:
            setattr(model, context.config.status_field.name, Model.Status.VALID)
            context.task.outcomes.create(
                severity=ValidationOutcome.OutcomeSeverity.PASSED,
                outcome_code=ValidationOutcome.ValidationOutcomeCode.PASSED,
                observed=None
            )
        else:
            model.status_schema = Model.Status.INVALID
            outcomes_to_save = list()
            outcomes_instances_to_save = list()
            # One violated constraint can give an error for every instance in the model: store the
            # first rows of each (type, attribute, instance type) group and one summary row for the rest.
            group_sizes = Counter()

            for line in output:
                message = json.loads(line)
                if message["level"] == "info":
                    # This currently only happens due to caught RecursionErrors in rule executor
                    continue
                feature = json.dumps({
                    'type': message['type'] if 'type' in message else None,
                    'attribute': message['attribute'] if 'attribute' in message else None
                })
                instance_type = message['instance'].get('type') if isinstance(message.get('instance'), dict) else None
                group_sizes[feature, instance_type] += 1
                if SCHEMA_MAX_OUTCOMES_PER_GROUP and group_sizes[feature, instance_type] > SCHEMA_MAX_OUTCOMES_PER_GROUP:
                    continue
                outcome = ValidationOutcome(
                    severity=ValidationOutcome.OutcomeSeverity.ERROR,
                    outcome_code=ValidationOutcome.ValidationOutcomeCode.SCHEMA_ERROR,
                    observed=message['message'],
                    feature=feature,
                    validation_task=context.task
                )
                outcomes_to_save.append(outcome)
                if 'instance' in message and message['instance'] is not None and 'id' in message['instance'] and 'type' in message['instance']:
                    instance = ModelInstance(
                            stepfile_id=message['instance']['id'],
                            ifc_type=message['instance']['type'],
                            model=model
                        )
                    outcome.instance_id = instance.stepfile_id # store for later reference (not persisted)
                    outcomes_instances_to_save.append(instance)

            ModelInstance.objects.bulk_create(outcomes_instances_to_save, batch_size=DJANGO_DB_BULK_CREATE_BATCH_SIZE, ignore_conflicts=True) #ignore existing
            model_instances = dict(ModelInstance.objects.filter(model_id=model.id).values_list('stepfile_id', 'id')) # retrieve all

            for outcome in outcomes_to_save:
                if outcome.instance_id:
                    instance_id = model_instances[outcome.instance_id]
                    if instance_id:
                        outcome.instance_id = instance_id

            for (feature, instance_type), size in group_sizes.items():
                if SCHEMA_MAX_OUTCOMES_PER_GROUP and size > SCHEMA_MAX_OUTCOMES_PER_GROUP:
                    omitted = size - SCHEMA_MAX_OUTCOMES_PER_GROUP
                    outcomes_to_save.append(ValidationOutcome(
                        severity=ValidationOutcome.OutcomeSeverity.ERROR,
                        outcome_code=ValidationOutcome.ValidationOutcomeCode.SCHEMA_ERROR,
                        observed=f"{omitted:,} more occurrence{'s' if omitted > 1 else ''}"
                                 f"{f' on {instance_type}' if instance_type else ''} not stored",
                        feature=feature,
                        omitted_occurrences=omitted,
                        validation_task=context.task
                    ))

            ValidationOutcome.objects.bulk_create(outcomes_to_save, batch_size=DJANGO_DB_BULK_CREATE_BATCH_SIZE)

        model.save(update_fields=['status_schema'])

        return "No IFC schema errors." if success else f"'ifcopenshell.validate' returned {len(output):,} errors."

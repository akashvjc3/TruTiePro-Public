"""Strict response parsing and validation against the Step 3 draft schema."""
import json
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f'Non-JSON numeric constant: {value}')


def parse_json(text):
    return json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)


def load_json(path):
    return parse_json(Path(path).read_text(encoding='utf-8-sig'))


def make_validator(schema_path):
    schema = load_json(schema_path)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def response_errors(response, case_id, validator):
    errors = []
    for error in validator.iter_errors(response):
        # Select the matching branch for a useful diagnostic when possible.
        if error.validator == 'oneOf' and isinstance(error.instance, dict):
            typ = error.instance.get('claim_type')
            branches = [i for i, branch in enumerate(error.validator_value)
                        if branch.get('properties', {}).get('claim_type', {}).get('const') == typ]
            matching = [e for e in error.context if branches and list(e.schema_path)[0] == branches[0]]
            if matching:
                for e in matching:
                    errors.append(f'{list(e.absolute_path)}: {e.message}')
                continue
        errors.append(f'{list(error.absolute_path)}: {error.message}')
    if errors:
        return errors
    if response['case_id'] != case_id:
        errors.append('Response case_id does not match input case_id')
    ids = [claim['claim_id'] for claim in response['claims']]
    if len(set(ids)) != len(ids):
        errors.append('Repeated claim_id')
    return errors

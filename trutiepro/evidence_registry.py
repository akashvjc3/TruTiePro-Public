"""Draft evidence contract for bounded one-to-one amount checks.

Input errors are distinct from erroneous model claims. No hidden truth is read.
"""
from datetime import date


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_id(value):
    return isinstance(value, str) and 0 < len(value) <= 128


def valid_date(value):
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


class EvidenceRegistry:
    def __init__(self, case):
        require(isinstance(case, dict), 'Case must be an object')
        require(set(case) == {'case_id', 'source', 'target', 'policy', 'match_groups'}, 'Unexpected or missing case fields')
        require(valid_id(case['case_id']), 'Invalid case_id')
        self.case = case
        self.entries = {}
        for side in ('source', 'target'):
            require(isinstance(case[side], list), f'{side} must be a list')
            for row in case[side]:
                require(isinstance(row, dict) and set(row) == {'id','reference','amount_minor','currency','date','account'}, 'Invalid record fields')
                require(valid_id(row['reference']) and valid_id(row['account']), 'Invalid record reference/account')
                require(type(row['amount_minor']) is int, 'Money must be integer minor units')
                require(row['currency'] in ('USD','EUR'), 'Unsupported currency')
                require(valid_date(row['date']), 'Invalid record date')
                self.add(side, row)
        p = case['policy']
        require(isinstance(p, dict) and set(p) == {'id','cutoff','source_complete','target_complete','tolerance_minor','amount_rule'}, 'Invalid policy fields')
        require(valid_date(p['cutoff']), 'Invalid cutoff')
        require(all(p[k] is None or type(p[k]) is bool for k in ('source_complete','target_complete')), 'Snapshot completeness must be true, false or null')
        require(type(p['tolerance_minor']) is int and p['tolerance_minor'] >= 0, 'Invalid tolerance')
        require(p['amount_rule'] in ('IDENTITY', None), 'Unsupported amount policy')
        self.add('policy', p)
        require(isinstance(case['match_groups'], list), 'match_groups must be a list')
        for group in case['match_groups']:
            require(isinstance(group, dict) and set(group) == {'id','source_ids','target_ids'}, 'Invalid match group fields')
            for side in ('source','target'):
                ids = group[side+'_ids']
                require(isinstance(ids,list) and ids and all(valid_id(i) for i in ids), 'Invalid group member IDs')
                require(len(set(ids)) == len(ids), 'Duplicate group member')
                require(all(i in self.entries and self.entries[i][0] == side for i in ids), 'Group contains absent or wrong-side record')
            self.add('group', group)

    def add(self, kind, item):
        key = item['id']
        require(valid_id(key) and key not in self.entries, 'Invalid or duplicate evidence ID')
        self.entries[key] = (kind,item)

    def get(self, key, kind):
        entry = self.entries.get(key)
        return entry[1] if entry and entry[0] == kind else None

    def reference_errors(self, claim):
        errors = []
        for side in ('source','target'):
            for key in claim[side+'_ids']:
                if self.get(key,side) is None:
                    errors.append(f'Unknown or wrong-side {side} ID: {key}')
        for key in claim.get('evidence_refs',[]):
            if key not in self.entries:
                errors.append(f'Unresolved evidence citation: {key}')
        return errors

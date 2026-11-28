from typing import Literal
from pydantic import BaseModel, Field, ConfigDict
import re

class Check(BaseModel):
    model_config = ConfigDict(extra='forbid')
    table_name: str
    column_name: str
    check_type: Literal['not_null', 'unique', 'valid_email']
    threshold: float = Field(ge=0, le=1)

class Plan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    checks: list[Check] = Field(min_length=1, max_length=20)

CUSTOMERS = [{'customer_id': 1, 'email': 'a@example.com'}, {'customer_id': 1, 'email': 'invalid'}, {'customer_id': None, 'email': None}, {'customer_id': 2, 'email': 'b@example.com'}]
ALLOWED = {'customer_id': {'not_null','unique'}, 'email': {'not_null','valid_email'}}

def execute(plan: Plan, rows=None):
    rows = CUSTOMERS if rows is None else rows
    for c in plan.checks:
        if c.table_name != 'customers' or c.check_type not in ALLOWED.get(c.column_name, set()):
            raise PermissionError('Check not authorized')
    results = []
    for c in plan.checks:
        values = [r[c.column_name] for r in rows]
        if c.check_type == 'unique':
            good = sum(v is not None and values.count(v)==1 for v in values)
        elif c.check_type == 'not_null':
            good = sum(v is not None for v in values)
        else:
            good = sum(isinstance(v,str) and bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v)) for v in values)
        rate = good / len(values) if values else None
        results.append({**c.model_dump(), 'rows':len(values), 'passing_rows':good,'pass_rate':rate,'status':'NO_DATA' if rate is None else 'PASS' if rate>=c.threshold else 'FAIL'})
    return results

if __name__ == '__main__':
    import json
    plan = Plan(checks=[Check(table_name='customers',column_name=col,check_type=kind,threshold=1.0) for col,kind in [('customer_id','not_null'),('customer_id','unique'),('email','valid_email')]])
    print(json.dumps(execute(plan),indent=2))

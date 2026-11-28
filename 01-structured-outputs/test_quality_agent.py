import pytest
from pydantic import ValidationError
from quality_agent import Plan, execute

def plan(**kwargs):
    return Plan(checks=[dict(table_name='customers',column_name='customer_id',check_type='unique',threshold=1.0) | kwargs])

def test_duplicate():
    assert execute(plan())[0]['pass_rate']==0.25

def test_null():
    assert execute(plan(check_type='not_null'))[0]['pass_rate']==0.75

def test_email():
    assert execute(plan(column_name='email',check_type='valid_email'))[0]['pass_rate']==0.5

def test_unauthorized():
    with pytest.raises(PermissionError): execute(plan(table_name='secrets'))

def test_invalid_threshold():
    with pytest.raises(ValidationError): plan(threshold=2)

def test_unknown_check():
    with pytest.raises(ValidationError): plan(check_type='execute_sql')

def test_empty():
    assert execute(plan(),[])[0]['status']=='NO_DATA'

def test_threshold():
    assert execute(plan(threshold=.25))[0]['status']=='PASS'

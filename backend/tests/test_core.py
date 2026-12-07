import math
from model import evaluate_hypotheses,entropy,information_gain,MODEL,rank_sources
from parsing import parse,observations

def test_math_and_contradiction():
 p=evaluate_hypotheses({'network':'unexpected_network_transfer','authentication':'unusual_authentication'})
 assert math.isclose(p[0],.8717948718,abs_tol=1e-9)
 p=evaluate_hypotheses({'network':'unexpected_network_transfer','authentication':'unusual_authentication','file_activity':'corroborated_backup_execution'})
 assert math.isclose(p[2],5/7,abs_tol=1e-9)
 assert math.isclose(sum(p),1)

def test_entropy_and_information_gain():
 assert entropy([1,0,0])==0
 assert math.isclose(entropy([.5,.5]),1)
 assert math.isclose(entropy([1/3]*3),math.log2(3))
 assert math.isclose(information_gain([1/3]*3,{'a':[.5,.5,.5],'b':[.5,.5,.5]})[0],0,abs_tol=1e-12)
 assert information_gain([1/3]*3,MODEL['authentication'])[0]>0
 assert rank_sources([1/3]*3,{'network':{'available':False}})==[]

def test_parser_rejects_invalid():
 import pytest
 with pytest.raises(ValueError): parse(b'bad,data\n1,2\n','network','test.csv')
 with pytest.raises(ValueError): parse(b'{bad','file_activity','test.json')
 with pytest.raises(ValueError): parse(b'','network','test.csv')

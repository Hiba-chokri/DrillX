from drillx.application.analytics.lithology import SignatureMatcher,HybridLithologyClassifier,KEYS,LithologyProcessor
from drillx.domain.results import Status,LithologyResult
from types import SimpleNamespace

def test_signature_inside_outside():
    m=SignatureMatcher({'a':{k:[1,2] for k in KEYS}})
    assert m.scores(dict.fromkeys(KEYS,1.5))['a']==1
    assert m.scores(dict.fromkeys(KEYS,100))['a']<.01

def test_hybrid_identified():
    h=HybridLithologyClassifier(None,None)
    assert h.decide({'a':1,'b':.1},{'a':.9,'b':.1}).candidates==('a',)

def test_hybrid_unknown():
    assert HybridLithologyClassifier(None,None).decide({'a':.01},{'a':1}).status==Status.UNAVAILABLE

def test_marl_ambiguity():
    r=HybridLithologyClassifier(None,None).decide({'Marne':1,'Marne phosphatée':.9},{'Marne':.99,'Marne phosphatée':.01})
    assert r.status==Status.AMBIGUOUS and len(r.candidates)==2

def test_disagreement():
    assert HybridLithologyClassifier(None,None).decide({'a':1,'b':.1},{'a':.1,'b':.9}).status==Status.AMBIGUOUS

def test_non_drilling():
    c=SimpleNamespace(measurement=SimpleNamespace(parameters={}),features={},operating_state='not_drilling')
    assert HybridLithologyClassifier(None,None).predict(c).status==Status.UNAVAILABLE

def test_strategy_substitution():
    class Fake:
        def predict(self,c): return LithologyResult(Status.AVAILABLE,candidates=('fake',))
    c=SimpleNamespace(results={}); assert LithologyProcessor(Fake()).process(c).results['lithology'].candidates==('fake',)

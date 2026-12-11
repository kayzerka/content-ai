from horary_engine.cusp_almuten import assess


def test_frawley_documented_example():
    r=assess(185.,"DAY","FRAWLEY")
    assert r['winner']=='Saturn'
    assert r['score_bounds']['Saturn']==[9,9]
    assert r['score_bounds']['Venus']==[5,5]
    assert r['score_bounds']['Moon']==[1,1]
    assert r['event_authority'] is False


def test_full_term_table_and_tie():
    for degree in (182.,184.):
        r=assess(degree,"DAY","FRAWLEY")
        assert r['winner']=='Saturn' and r['score_bounds']['Saturn']==[9,9]
    r=assess(155.,"DAY","FRAWLEY")
    assert r['winner']=='Mercury' and r['score_bounds']['Mercury']==[11,11]
    r=assess(21.,"DAY","FRAWLEY")
    assert r['winner'] is None and r['possible_winners']==['Mars','Sun']


def test_lilly_and_frawley_boundary_stays_independent():
    assert assess(6.,'DAY','LILLY')['rulers']['term']=='Jupiter'
    assert assess(6.,'DAY','FRAWLEY')['rulers']['term']=='Venus'

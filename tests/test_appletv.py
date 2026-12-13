from pley.appletv import clock, started_over


def test_clock():
    assert clock(4159000) == "1:09:19"
    assert clock(0) == "0:00:00"


def test_started_over():
    assert started_over(4159000, 0)
    assert started_over(4159000, 12000)
    assert not started_over(4159000, 4159000)  # resumed
    assert not started_over(0, 0)  # nothing saved
    assert not started_over(45000, 0)  # too little saved to matter

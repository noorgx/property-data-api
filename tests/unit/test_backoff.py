from propdata.webhooks.worker import backoff


def test_backoff_doubles_with_jitter():
    for attempts in range(6):
        d = backoff(attempts, base=10)
        assert 10 * 2 ** attempts * 0.8 <= d <= 10 * 2 ** attempts * 1.2

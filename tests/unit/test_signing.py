from propdata.webhooks.signing import headers, new_secret, sign, verify

# Vector from the Standard Webhooks spec repository.
SPEC_SECRET = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"
SPEC_ID, SPEC_TS = "msg_p5jXN8AQM9LWM0D4loKWxJek", 1614265330
SPEC_BODY = b'{"test": 2432232314}'


def test_matches_the_spec_vector():
    assert sign(SPEC_SECRET, SPEC_ID, SPEC_TS, SPEC_BODY) == "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="


def test_verify_accepts_own_signature_and_rejects_tampering():
    s = new_secret()
    h = headers(s, "evt_1", b"{}", now=1_000_000)
    assert verify(s, h, b"{}", now=1_000_010)
    assert not verify(s, h, b'{"x":1}', now=1_000_010)
    assert not verify(new_secret(), h, b"{}", now=1_000_010)


def test_verify_rejects_old_timestamps():
    s = new_secret()
    h = headers(s, "evt_1", b"{}", now=1_000_000)
    assert not verify(s, h, b"{}", now=1_000_000 + 301)

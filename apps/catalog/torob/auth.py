import jwt

TOROB_PUBLIC_KEY = """-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAt6Mu4T0pBORY11W+QeM35UsmLO3vsf+6yKpFDEImFk0=
-----END PUBLIC KEY-----"""


class TorobTokenError(Exception):
    pass


def verify_torob_token(token, expected_audience):
    try:
        return jwt.decode(
            token,
            key=TOROB_PUBLIC_KEY,
            algorithms=['EdDSA'],
            audience=expected_audience,
            options={'require': ['exp', 'nbf', 'aud']},
        )
    except jwt.PyJWTError as exc:
        raise TorobTokenError(str(exc)) from exc

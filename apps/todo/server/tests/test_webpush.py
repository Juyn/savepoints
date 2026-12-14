import unittest

from cryptography.hazmat.primitives.asymmetric import ec

from savepoints_todo import webpush
from savepoints_todo.webpush import b64u, unb64u


def _priv(b64: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(unb64u(b64), "big"), ec.SECP256R1())


class Rfc8291Vector(unittest.TestCase):
    """RFC 8291, Section 5 and Appendix A."""

    PLAINTEXT = b"When I grow up, I want to be a watermelon"
    AS_PRIVATE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
    UA_PUBLIC = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
    UA_PRIVATE = "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"
    SALT = "DGv6ra1nlYgDCS1FRnbzlw"
    AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
    HEADER = ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27ml"
              "mlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8")
    CIPHERTEXT = "8pfeW0KbunFT06SuDKoJH9Ql87S1QUrdirN6GcG7sFz1y1sqLgVi1VhjVkHsUoEsbI_0LpXMuGvnzQ"

    def test_encrypt_matches_rfc(self):
        body = webpush.encrypt(self.PLAINTEXT, self.UA_PUBLIC, self.AUTH,
                               salt=unb64u(self.SALT), server_key=_priv(self.AS_PRIVATE))
        self.assertEqual(body, unb64u(self.HEADER) + unb64u(self.CIPHERTEXT))

    def test_roundtrip(self):
        ua = ec.generate_private_key(ec.SECP256R1())
        ua_pub = b64u(ua.public_key().public_bytes(
            webpush.serialization.Encoding.X962, webpush.serialization.PublicFormat.UncompressedPoint))
        auth = b"0123456789abcdef"
        body = webpush.encrypt("Matin : 2 oublis".encode(), ua_pub, b64u(auth))
        self.assertEqual(webpush.decrypt(body, ua, auth).decode(), "Matin : 2 oublis")


class VapidHeader(unittest.TestCase):
    def test_jwt_verifies(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
        import json

        v = webpush.Vapid(ec.generate_private_key(ec.SECP256R1()), "mailto:admin@example.invalid")
        h = v.header("https://fcm.googleapis.com/fcm/send/abc")
        t = h.split("t=")[1].split(",")[0]
        head, claims, sig = t.split(".")
        raw = unb64u(sig)
        der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        v.key.public_key().verify(der, f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))
        self.assertEqual(json.loads(unb64u(claims))["aud"], "https://fcm.googleapis.com")
        self.assertIn("k=" + v.public_key, h)


if __name__ == "__main__":
    unittest.main()

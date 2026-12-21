import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'local-ca-sign.sh')


def openssl(*args):
    return subprocess.run(['openssl', *args], capture_output=True, text=True)


class LocalCa(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        subprocess.run(['sh', SCRIPT, 'pi.local', self.dir], check=True)
        self.ca = os.path.join(self.dir, 'savepoints-ca.crt')

    def verify(self, host):
        return openssl('verify', '-CAfile', self.ca, '-verify_hostname', host,
                       os.path.join(self.dir, 'fullchain.pem')).returncode == 0

    def test_the_certificate_is_valid_for_this_host_only(self):
        self.assertTrue(self.verify('pi.local'))
        self.assertFalse(self.verify('example.com'))

    def test_the_authority_key_is_gone(self):
        ca_key = openssl('x509', '-in', self.ca, '-noout', '-pubkey').stdout
        self.assertIn('PUBLIC KEY', ca_key)
        for name in os.listdir(self.dir):
            left = openssl('pkey', '-in', os.path.join(self.dir, name), '-pubout')
            self.assertNotEqual(left.stdout, ca_key, name)

    def test_the_authority_is_limited_to_this_host(self):
        text = openssl('x509', '-in', self.ca, '-noout', '-text').stdout
        self.assertIn('Name Constraints: critical', text)
        self.assertIn('DNS:pi.local', text)


if __name__ == '__main__':
    unittest.main()

"""Isolated HTTP regression checks; never reads or writes production data."""
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from server import GuandanServer
from backend.access import token_hash


class AccessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.temp.name) / 'tournaments.json'
        salt = bytes.fromhex('00112233445566778899aabbccddeeff')
        users = {'owner': salt.hex() + '$' + hashlib.pbkdf2_hmac('sha256', b'test-password', salt, 240000).hex()}
        cls.server = GuandanServer(('127.0.0.1', 0), cls.path, users)
        cls.access = cls.server.access
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.temp.cleanup()

    def request(self, path, body=None, cookie='', method=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
        conn.request(method or ('GET' if body is None else 'POST'), path, None if body is None else json.dumps(body), {'Content-Type':'application/json', 'Cookie':cookie})
        r = conn.getresponse()
        result = r.status, json.loads(r.read()), (r.getheader('Set-Cookie') or '').split(';')[0]
        conn.close()
        return result

    def test_read_only(self):
        _, _, admin = self.request('/api/login', {'username': 'owner', 'password': 'test-password'})
        _, issued, _ = self.request('/api/admin/credentials', {'read_only': True}, admin)
        _, info, viewer = self.request('/api/access', {'code': issued['code']})
        self.assertTrue(info['read_only'])
        self.assertTrue(self.request('/api/session', cookie=viewer)[1]['read_only'])
        self.assertEqual(self.request('/api/tournaments', cookie=viewer)[0], 200)
        for path in ['/api/tournament', '/api/tournaments', '/api/round/results', '/api/round/next']:
            with self.subTest(path=path):
                self.assertEqual(self.request(path, {}, viewer)[0], 403)
        self.assertEqual(self.request('/api/tournaments/1', cookie=viewer, method='DELETE')[0], 403)
        self.assertFalse(self.path.exists())

    def test_legacy_credential(self):
        issued = self.access.issue('旧版凭证', 12)
        with self.access.file.edit() as data:
            del data['credentials'][-1]['read_only']
        _, info, guest = self.request('/api/access', {'code': issued['code']})
        self.assertFalse(info['read_only'])
        self.assertFalse(self.request('/api/session', cookie=guest)[1]['read_only'])

    def test_lifecycle(self):
        self.assertEqual(self.request('/api/tournaments')[0],401)
        self.assertEqual(self.request('/api/admin/credentials')[0],401)
        self.assertEqual(self.request('/api/login',{'username':'owner','password':'wrong'})[0],401)
        status, _, admin = self.request('/api/login',{'username':'owner','password':'test-password'})
        self.assertEqual(status,200)
        self.assertEqual(self.request('/api/tournaments',cookie=admin)[0],401)
        self.assertEqual(self.request('/api/admin/credentials',{'hours':0},admin)[0],400)
        _, issued, _ = self.request('/api/admin/credentials',{'name':'张先生','hours':24},admin)
        self.assertEqual(issued['credential']['expires']-issued['credential']['created'],86400)
        self.assertNotIn(issued['code'].replace('-',''),self.access.file.path.read_text())
        self.assertEqual(self.request('/api/access',{'code':'wrong'})[0],401)
        status, welcome, guest = self.request('/api/access',{'code':issued['code'].lower()},'')
        self.assertEqual(status,200)
        self.assertEqual(welcome['name'],'张先生')
        self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],200)
        self.assertEqual(self.request('/api/admin/credentials',cookie=guest)[0],401)
        self.assertEqual(self.request('/api/admin/revoke',{'id':issued['credential']['id']},guest)[0],401)
        self.request('/api/logout',{},guest)
        self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],401)
        _, _, guest = self.request('/api/access',{'code':issued['code']})
        self.request('/api/admin/revoke',{'id':issued['credential']['id']},admin)
        self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],401)
        self.assertEqual(self.request('/api/access',{'code':issued['code']})[0],401)
        _, issued, _ = self.request('/api/admin/credentials',{'name':'到期检查','hours':1},admin)
        _, _, guest = self.request('/api/access',{'code':issued['code']})
        with self.access.file.edit() as data:
            data['credentials'][-1]['expires']=1
        self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],401)
        self.assertEqual(self.request('/api/access',{'code':issued['code']})[0],401)
        for payload in ({}, {'name': '   '}):
            status, issued, _ = self.request('/api/admin/credentials',payload,admin)
            self.assertEqual(status,200)
            self.assertEqual(issued['credential']['name'],'')
            self.assertEqual(issued['credential']['expires']-issued['credential']['created'],43200)
            _, welcome, guest = self.request('/api/access',{'code':issued['code']})
            self.assertEqual(welcome['name'],'')
            self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],200)
            self.request('/api/admin/revoke',{'id':issued['credential']['id']},admin)
            self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],401)
        status, issued, _ = self.request('/api/admin/credentials',{'name':'永久凭证测试','hours':None},admin)
        self.assertEqual(status,200)
        self.assertIsNone(issued['credential']['expires'])
        _, welcome, guest = self.request('/api/access',{'code':issued['code']})
        self.assertIsNone(welcome['expires'])
        self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],200)
        # Permanent credentials can be reused after a browser session expires.
        with self.access.file.edit() as data:
            data['sessions'][token_hash(guest.split('=',1)[1])]['expires']=1
        self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],401)
        status, _, guest = self.request('/api/access',{'code':issued['code']})
        self.assertEqual(status,200)
        self.request('/api/admin/revoke',{'id':issued['credential']['id']},admin)
        self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],401)
        self.assertEqual(self.request('/api/access',{'code':issued['code']})[0],401)
        # Deleting revoked, expired, or active credentials removes only that record.
        _, listed, _ = self.request('/api/admin/credentials',cookie=admin)
        for record in listed['credentials']:
            self.assertEqual(self.request('/api/admin/delete',{'id':record['id']},admin)[0],200)
        _, issued, _ = self.request('/api/admin/credentials',{'name':'删除测试','hours':None},admin)
        _, _, guest = self.request('/api/access',{'code':issued['code']})
        self.assertEqual(self.request('/api/admin/delete',{'id':issued['credential']['id']},guest)[0],401)
        self.assertEqual(self.request('/api/admin/delete',{'id':issued['credential']['id']},admin)[0],200)
        self.assertEqual(self.request('/api/admin/delete',{'id':issued['credential']['id']},admin)[0],404)
        self.assertEqual(self.request('/api/tournaments',cookie=guest)[0],401)
        self.assertEqual(self.request('/api/access',{'code':issued['code']})[0],401)
        self.assertEqual(self.request('/api/admin/credentials',cookie=admin)[1]['credentials'],[])
        old=self.access.users['owner'];self.access.users['owner']='changed'
        self.assertEqual(self.request('/api/admin/credentials',cookie=admin)[0],401)
        self.access.users['owner']=old
        self.request('/api/admin/logout',{},admin)
        self.assertEqual(self.request('/api/admin/credentials',cookie=admin)[0],401)
        self.assertFalse(self.path.exists())

if __name__ == '__main__':
    unittest.main()

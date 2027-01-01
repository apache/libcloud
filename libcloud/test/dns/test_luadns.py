# Licensed to the Apache Software Foundation (ASF) under one or more
# contributor license agreements.  See the NOTICE file distributed with
# this work for additional information regarding copyright ownership.
# The ASF licenses this file to You under the Apache License, Version 2.0
# (the "License"); you may not use this file except in compliance with
# the License.  You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import sys
import unittest

from libcloud.test import MockHttp
from libcloud.dns.base import Zone, Record
from libcloud.dns.types import (
    RecordType,
    ZoneDoesNotExistError,
    ZoneAlreadyExistsError,
    RecordDoesNotExistError,
)
from libcloud.utils.py3 import httplib
from libcloud.test.secrets import DNS_PARAMS_LUADNS
from libcloud.common.luadns import LuadnsResponse, LuadnsException
from libcloud.dns.drivers.luadns import LuadnsDNSDriver
from libcloud.test.file_fixtures import DNSFileFixtures


class LuadnsTests(unittest.TestCase):
    def setUp(self):
        LuadnsMockHttp.type = None
        LuadnsMockHttp.history.clear()
        LuadnsDNSDriver.connectionCls.conn_class = LuadnsMockHttp
        self.driver = LuadnsDNSDriver(*DNS_PARAMS_LUADNS)
        self.test_zone = Zone(
            id="11",
            type="master",
            ttl=None,
            domain="example.com",
            extra={},
            driver=self.driver,
        )
        self.test_record = Record(
            id="13",
            type=RecordType.A,
            name="example.com",
            zone=self.test_zone,
            data="127.0.0.1",
            driver=self,
            extra={},
        )

    def assertHasKeys(self, dictionary, keys):
        for key in keys:
            self.assertTrue(key in dictionary, 'key "%s" not in dictionary' % key)

    def test_list_zones_empty(self):
        LuadnsMockHttp.type = "EMPTY_ZONES_LIST"
        zones = self.driver.list_zones()

        self.assertEqual(zones, [])

    def test_list_zones_success(self):
        zones = self.driver.list_zones()

        sent = LuadnsMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/zones")

        self.assertEqual(len(zones), 2)

        zone = zones[0]
        self.assertEqual(zone.id, "1")
        self.assertEqual(zone.domain, "example.com")
        self.assertIsNone(zone.type)
        self.assertEqual(zone.driver, self.driver)
        self.assertIsNone(zone.ttl)

        second_zone = zones[1]
        self.assertEqual(second_zone.id, "2")
        self.assertEqual(second_zone.domain, "example.net")
        self.assertIsNone(second_zone.type)
        self.assertEqual(second_zone.driver, self.driver)
        self.assertIsNone(second_zone.ttl)

    def test_get_zone_zone_does_not_exist(self):
        LuadnsMockHttp.type = "ZONE_DOES_NOT_EXIST"
        try:
            self.driver.get_zone(zone_id="13")
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, "13")
        else:
            self.fail("Exception was not thrown")

    def test_get_zone_success(self):
        LuadnsMockHttp.type = "GET_ZONE_SUCCESS"
        zone = self.driver.get_zone(zone_id="31")

        sent = LuadnsMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/zones/31")

        self.assertEqual(zone.id, "31")
        self.assertEqual(zone.domain, "example.org")
        self.assertIsNone(zone.type)
        self.assertIsNone(zone.ttl)
        self.assertEqual(zone.driver, self.driver)

    def test_delete_zone_success(self):
        LuadnsMockHttp.type = "DELETE_ZONE_SUCCESS"
        zone = self.test_zone
        status = self.driver.delete_zone(zone=zone)

        sent = LuadnsMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, f"/v1/zones/{zone.id}")

        self.assertEqual(status, True)

    def test_delete_zone_zone_does_not_exist(self):
        LuadnsMockHttp.type = "DELETE_ZONE_ZONE_DOES_NOT_EXIST"
        zone = self.test_zone
        try:
            self.driver.delete_zone(zone=zone)
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, "11")
        else:
            self.fail("Exception was not thrown")

    def test_create_zone_success(self):
        LuadnsMockHttp.type = "CREATE_ZONE_SUCCESS"
        zone = self.driver.create_zone(domain="example.org")

        sent = LuadnsMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/v1/zones")
        self.assertEqual(sent.json["name"], "example.org")

        self.assertEqual(zone.id, "3")
        self.assertEqual(zone.domain, "example.org")
        self.assertIsNone(zone.type)
        self.assertIsNone(zone.ttl)
        self.assertEqual(zone.driver, self.driver)

    def test_create_zone_zone_zone_already_exists(self):
        LuadnsMockHttp.type = "CREATE_ZONE_ZONE_ALREADY_EXISTS"
        try:
            self.driver.create_zone(domain="test.com")
        except ZoneAlreadyExistsError as e:
            self.assertEqual(e.zone_id, "test.com")
        else:
            self.fail("Exception was not thrown")

    def test_list_records_empty(self):
        LuadnsMockHttp.type = "EMPTY_RECORDS_LIST"
        zone = self.test_zone
        records = self.driver.list_records(zone=zone)

        self.assertEqual(records, [])

    def test_list_records_success(self):
        LuadnsMockHttp.type = "LIST_RECORDS_SUCCESS"
        zone = self.test_zone
        records = self.driver.list_records(zone=zone)

        sent = LuadnsMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, f"/v1/zones/{zone.id}/records")

        self.assertEqual(len(records), 2)

        record = records[0]
        self.assertEqual(record.id, "6683")
        self.assertEqual(record.ttl, 86400)
        self.assertEqual(record.type, "NS")
        self.assertEqual(record.fqdn, "example.com.")
        self.assertEqual(record.data, "b.ns.luadns.net.")
        self.assertEqual(record.zone, self.test_zone)
        self.assertEqual(record.zone.id, "11")

        second_record = records[1]
        self.assertEqual(second_record.id, "6684")
        self.assertEqual(second_record.type, "NS")
        self.assertEqual(second_record.fqdn, "example.com.")
        self.assertEqual(second_record.data, "a.ns.luadns.net.")
        self.assertEqual(second_record.zone, self.test_zone)

    def test_get_record_record_does_not_exist(self):
        LuadnsMockHttp.type = "GET_RECORD_RECORD_DOES_NOT_EXIST"
        try:
            self.driver.get_record(zone_id="31", record_id="31")
        except RecordDoesNotExistError as e:
            self.assertEqual(e.record_id, "31")
        else:
            self.fail("Exception was not thrown")

    def test_get_record_success(self):
        LuadnsMockHttp.type = "GET_RECORD_SUCCESS"
        record = self.driver.get_record(zone_id="31", record_id="31")

        sent = LuadnsMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/zones/31/records/31")

        self.assertEqual(record.id, "31")
        self.assertEqual(record.type, "MX")
        self.assertEqual(record.ttl, 300)
        self.assertEqual(record.extra["ttl"], 300)
        self.assertEqual(record.fqdn, "example.org.")
        self.assertEqual(record.data, "10 mail.example.com.")

    def test_delete_record_success(self):
        LuadnsMockHttp.type = "DELETE_RECORD_SUCCESS"
        record = self.test_record
        status = self.driver.delete_record(record=record)

        sent = LuadnsMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, f"/v1/zones/{record.zone.id}/records/{record.id}")

        self.assertEqual(status, True)

    def test_delete_record_RECORD_DOES_NOT_EXIST_ERROR(self):
        LuadnsMockHttp.type = "DELETE_RECORD_RECORD_DOES_NOT_EXIST"
        record = self.test_record
        try:
            self.driver.delete_record(record=record)
        except RecordDoesNotExistError as e:
            self.assertEqual(e.record_id, "13")
        else:
            self.fail("Exception was not thrown")

    def test_create_record_success(self):
        LuadnsMockHttp.type = "CREATE_RECORD_SUCCESS"
        record = self.driver.create_record(
            name="example.com.",
            zone=self.test_zone,
            type="A",
            data="127.0.0.1",
            extra={"ttl": 13},
        )

        sent = LuadnsMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, f"/v1/zones/{self.test_zone.id}/records")
        self.assertEqual(sent.json["name"], "example.com.")
        self.assertEqual(sent.json["type"], "A")
        self.assertEqual(sent.json["content"], "127.0.0.1")
        self.assertEqual(sent.json["ttl"], 13)

        self.assertEqual(record.id, "31")
        self.assertEqual(record.fqdn, "example.com.")
        self.assertEqual(record.data, "127.0.0.1")
        self.assertEqual(record.ttl, 13)

    def test_record_already_exists_error(self):
        pass


class LuadnsMockHttp(MockHttp):
    fixtures = DNSFileFixtures("luadns")
    keep_history = True

    def _v1_zones(self, method, url, body, headers):
        body = self.fixtures.load("zones_list.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_EMPTY_ZONES_LIST(self, method, url, body, headers):
        body = self.fixtures.load("empty_zones_list.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_13_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_31_GET_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_zone.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_11_DELETE_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("delete_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_11_DELETE_ZONE_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_CREATE_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("create_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_CREATE_ZONE_ZONE_ALREADY_EXISTS(self, method, url, body, headers):
        body = self.fixtures.load("zone_already_exists.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_11_records_EMPTY_RECORDS_LIST(self, method, url, body, headers):
        body = self.fixtures.load("empty_records_list.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_11_records_LIST_RECORDS_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("records_list.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_31_records_31_GET_RECORD_RECORD_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("record_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_31_GET_RECORD_RECORD_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("get_zone.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_31_GET_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_zone.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_31_records_31_GET_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_record.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_11_records_13_DELETE_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("delete_record_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_11_records_13_DELETE_RECORD_RECORD_DOES_NOT_EXIST(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("record_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_11_records_CREATE_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("create_record_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]


class LuadnsResponseStateLeakTests(unittest.TestCase):
    """
    Regression test: Response instances must not share the class-level
    errors/objects lists. Previously LuadnsResponse appended to class-level lists,
    so parsed objects from earlier responses accumulated in later ones
    (e.g. get_zone() reading response.objects[0] got stale data) and
    errors leaked between requests.
    """

    @staticmethod
    def _raw_response(body):
        from types import SimpleNamespace

        return SimpleNamespace(
            headers={},
            body=body,
            text=body,
            status_code=200,
            reason="OK",
            request=None,
            iter_content=lambda *args: iter([]),
        )

    def test_objects_do_not_accumulate_across_responses(self):
        r1 = LuadnsResponse(response=self._raw_response('{"zones": []}'), connection=None)
        self.assertEqual(len(r1.objects), 1)
        r2 = LuadnsResponse(response=self._raw_response('{"zones": [1]}'), connection=None)
        self.assertEqual(len(r2.objects), 1)
        self.assertEqual(len(r1.objects), 1)

    def test_errors_do_not_leak_across_responses(self):
        with self.assertRaises(LuadnsException):
            LuadnsResponse(
                response=self._raw_response('{"message": "unauthorized"}'), connection=None
            )
        resp = LuadnsResponse(response=self._raw_response('{"zones": []}'), connection=None)
        self.assertTrue(resp.success())
        self.assertEqual(len(resp.errors), 0)


if __name__ == "__main__":
    sys.exit(unittest.main())

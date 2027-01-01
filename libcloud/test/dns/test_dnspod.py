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
    RecordAlreadyExistsError,
)
from libcloud.utils.py3 import httplib, parse_qs
from libcloud.test.secrets import DNS_PARAMS_DNSPOD
from libcloud.common.dnspod import DNSPodResponse, DNSPodException
from libcloud.dns.drivers.dnspod import DNSPodDNSDriver
from libcloud.test.file_fixtures import DNSFileFixtures


class DNSPodDNSTests(unittest.TestCase):
    def setUp(self):
        DNSPodMockHttp.type = None
        DNSPodMockHttp.history.clear()
        DNSPodDNSDriver.connectionCls.conn_class = DNSPodMockHttp
        self.driver = DNSPodDNSDriver(*DNS_PARAMS_DNSPOD)
        self.test_zone = Zone(
            id="11",
            type="master",
            ttl=None,
            domain="test.com",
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

    def test_one_equals_one(self):
        self.assertEqual(1, 1)

    def test_provider_relative_name_ending_in_zone_is_preserved(self):
        record = self.driver._to_record(
            {"id": "17", "name": "www.test.com", "type": "A", "value": "192.0.2.1"},
            self.test_zone,
        )
        self.assertEqual(record.name, "www.test.com")
        self.assertEqual(record.hostname, "www.test.com.test.com")
        self.assertIsNone(record.ttl)

    def test_list_zones_empty(self):
        DNSPodMockHttp.type = "EMPTY_ZONES_LIST"
        zones = self.driver.list_zones()

        self.assertEqual(zones, [])

    def test_list_zones_success(self):
        DNSPodMockHttp.type = "LIST_ZONES"
        zones = self.driver.list_zones()

        sent = DNSPodMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/Domain.List")

        self.assertEqual(len(zones), 1)

        zone = zones[0]
        self.assertEqual(zone.id, "6")
        self.assertEqual(zone.domain, "dnspod.com")
        self.assertIsNone(zone.type)
        self.assertEqual(zone.driver, self.driver)
        self.assertEqual(zone.ttl, "600")

    def test_get_zone_zone_does_not_exist(self):
        DNSPodMockHttp.type = "ZONE_DOES_NOT_EXIST"
        try:
            self.driver.get_zone(zone_id="13")
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, "13")
        else:
            self.fail("Exception was not thrown")

    def test_get_zone_success(self):
        DNSPodMockHttp.type = "GET_ZONE_SUCCESS"
        zone = self.driver.get_zone(zone_id="6")

        sent = DNSPodMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/Domain.Info")
        data = parse_qs(sent.body)
        self.assertIn("6", data["domain_id"])

        self.assertEqual(zone.id, "6")
        self.assertEqual(zone.domain, "dnspod.com")
        self.assertIsNone(zone.type)
        self.assertEqual(zone.ttl, "600")
        self.assertEqual(zone.driver, self.driver)

    def test_delete_zone_success(self):
        DNSPodMockHttp.type = "DELETE_ZONE_SUCCESS"
        zone = self.test_zone
        status = self.driver.delete_zone(zone=zone)

        sent = DNSPodMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/Domain.Remove")
        data = parse_qs(sent.body)
        self.assertIn(zone.id, data["domain_id"])

        self.assertEqual(status, True)

    def test_delete_zone_zone_does_not_exist(self):
        DNSPodMockHttp.type = "DELETE_ZONE_ZONE_DOES_NOT_EXIST"
        zone = self.test_zone
        try:
            self.driver.delete_zone(zone=zone)
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, "11")
        else:
            self.fail("Exception was not thrown")

    def test_create_zone_success(self):
        DNSPodMockHttp.type = "CREATE_ZONE_SUCCESS"
        zone = self.driver.create_zone(domain="api2.com")

        sent = DNSPodMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/Domain.Create")
        data = parse_qs(sent.body)
        self.assertIn("api2.com", data["domain"])

        self.assertEqual(zone.id, "3")
        self.assertEqual(zone.domain, "api2.com")
        self.assertIsNone(zone.type)
        self.assertIsNone(zone.ttl)
        self.assertEqual(zone.driver, self.driver)

    def test_create_zone_zone_zone_already_exists(self):
        DNSPodMockHttp.type = "CREATE_ZONE_ZONE_ALREADY_EXISTS"
        try:
            self.driver.create_zone(domain="test.com")
        except ZoneAlreadyExistsError as e:
            self.assertEqual(e.zone_id, "test.com")
        else:
            self.fail("Exception was not thrown")

    def test_list_records_success(self):
        DNSPodMockHttp.type = "LIST_RECORDS_SUCCESS"
        zone = self.test_zone
        records = self.driver.list_records(zone=zone)

        sent = DNSPodMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/Record.List")
        data = parse_qs(sent.body)
        self.assertIn(zone.id, data["domain_id"])

        first_record = records[0]

        self.assertEqual(len(records), 5)
        self.assertEqual(first_record.zone, zone)
        self.assertEqual(first_record.type, "A")
        self.assertEqual(first_record.name, "")
        self.assertEqual(first_record.id, "50")
        self.assertEqual(first_record.ttl, 600)

    def test_get_record_success(self):
        DNSPodMockHttp.type = "GET_RECORD_SUCCESS"
        record = self.driver.get_record(zone_id="6", record_id="50")

        sent = DNSPodMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/Record.Info")
        body = parse_qs(sent.body)
        self.assertIn("6", body["domain_id"])
        self.assertIn("50", body["record_id"])

        self.assertEqual(record.id, "50")
        self.assertEqual(record.type, "A")
        self.assertEqual(record.name, "")
        self.assertEqual(record.data, "96.126.115.73")
        self.assertEqual(record.ttl, 600)
        self.assertEqual(record.extra["ttl"], "600")

    def test_delete_record_success(self):
        DNSPodMockHttp.type = "DELETE_RECORD_SUCCESS"
        record = self.test_record
        status = self.driver.delete_record(record=record)

        self.assertEqual(status, True)

    def test_delete_record_RECORD_DOES_NOT_EXIST_ERROR(self):
        DNSPodMockHttp.type = "DELETE_RECORD_RECORD_DOES_NOT_EXIST"
        record = self.test_record
        try:
            self.driver.delete_record(record=record)
        except RecordDoesNotExistError as e:
            self.assertEqual(e.record_id, "13")
        else:
            self.fail("Exception was not thrown")

    def test_create_record_success(self):
        DNSPodMockHttp.type = "CREATE_RECORD_SUCCESS"
        record = self.driver.create_record(
            name="",
            zone=self.test_zone,
            type="A",
            data="96.126.115.73",
            extra={"ttl": 13, "record_line": "default"},
        )

        # [0] /Record.Create
        # [1] /Record.Info
        sent = DNSPodMockHttp.history[0]
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/Record.Create")
        data = parse_qs(sent.body)
        self.assertIn(self.test_zone.id, data["domain_id"])
        self.assertIn("A", data["record_type"])
        self.assertIn("@", data["sub_domain"])
        self.assertIn("96.126.115.73", data["value"])
        self.assertIn("13", data["ttl"])
        self.assertIn("default", data["record_line"])

        self.assertEqual(record.id, "50")
        self.assertEqual(record.name, "")
        self.assertEqual(record.data, "96.126.115.73")
        self.assertEqual(record.ttl, 600)

    def test_create_record_normalizes_fqdn(self):
        DNSPodMockHttp.type = "CREATE_RECORD_SUCCESS"
        self.driver.create_record(
            name="www.test.com.",
            zone=self.test_zone,
            type="A",
            data="192.0.2.1",
            extra={"ttl": 300, "record_line": "default"},
        )
        sent = DNSPodMockHttp.history[0]
        data = parse_qs(sent.body)
        self.assertEqual(data["sub_domain"], ["www"])

    def test_create_record_already_exists_error(self):
        DNSPodMockHttp.type = "RECORD_EXISTS"
        try:
            self.driver.create_record(
                name="@",
                zone=self.test_zone,
                type="A",
                data="92.126.115.73",
                extra={"ttl": 13, "record_line": "default"},
            )
        except RecordAlreadyExistsError as e:
            self.assertEqual(e.value, "@")
        else:
            self.fail("Exception was not thrown")


class DNSPodMockHttp(MockHttp):
    fixtures = DNSFileFixtures("dnspod")
    keep_history = True

    def _Domain_List_EMPTY_ZONES_LIST(self, method, url, body, headers):
        body = self.fixtures.load("empty_zones_list.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Domain_List_LIST_ZONES(self, method, url, body, headers):
        body = self.fixtures.load("list_zones.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Domain_Info_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.json")

        return 404, body, {}, httplib.responses[httplib.OK]

    def _Domain_Info_GET_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Domain_Remove_DELETE_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("delete_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Domain_Remove_DELETE_ZONE_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Domain_Create_CREATE_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("create_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Domain_Create_CREATE_ZONE_ZONE_ALREADY_EXISTS(self, method, url, body, headers):
        body = self.fixtures.load("zone_already_exists.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Record_List_LIST_RECORDS_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("list_records.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Record_Info_GET_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_record.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Domain_Info_GET_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Record_Remove_DELETE_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("delete_record_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Record_Remove_DELETE_RECORD_RECORD_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("delete_record_record_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Record_Create_CREATE_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_record.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Domain_Info_CREATE_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Record_Info_CREATE_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_record.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _Record_Create_RECORD_EXISTS(self, method, url, body, headers):
        body = self.fixtures.load("record_already_exists.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]


class DNSPodResponseStateLeakTests(unittest.TestCase):
    """
    Regression test: Response instances must not share the class-level
    errors/objects lists. Previously DNSPodResponse appended to class-level lists,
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
        r1 = DNSPodResponse(
            response=self._raw_response('{"status": {"code": "1"}}'), connection=None
        )
        self.assertEqual(len(r1.objects), 1)
        r2 = DNSPodResponse(
            response=self._raw_response('{"status": {"code": "1"}}'), connection=None
        )
        self.assertEqual(len(r2.objects), 1)
        self.assertEqual(len(r1.objects), 1)

    def test_errors_do_not_leak_across_responses(self):
        with self.assertRaises(DNSPodException):
            DNSPodResponse(
                response=self._raw_response('{"status": {"code": "5", "message": "login error"}}'),
                connection=None,
            )
        resp = DNSPodResponse(
            response=self._raw_response('{"status": {"code": "1"}}'), connection=None
        )
        self.assertTrue(resp.success())
        self.assertEqual(len(resp.errors), 0)


if __name__ == "__main__":
    sys.exit(unittest.main())

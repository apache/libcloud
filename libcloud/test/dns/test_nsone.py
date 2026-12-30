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
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from libcloud.test import MockHttp
from libcloud.dns.base import Zone, Record
from libcloud.dns.types import (
    RecordType,
    ZoneDoesNotExistError,
    ZoneAlreadyExistsError,
    RecordDoesNotExistError,
    RecordAlreadyExistsError,
)
from libcloud.utils.py3 import httplib
from libcloud.common.nsone import NsOneResponse, NsOneException
from libcloud.test.secrets import DNS_PARAMS_NSONE
from libcloud.dns.drivers.nsone import NsOneDNSDriver
from libcloud.test.file_fixtures import DNSFileFixtures


class NsOneTests(unittest.TestCase):
    def setUp(self):
        NsOneMockHttp.type = None
        NsOneMockHttp.history.clear()
        NsOneDNSDriver.connectionCls.conn_class = NsOneMockHttp
        self.driver = NsOneDNSDriver(*DNS_PARAMS_NSONE)
        self.example_zone = Zone(
            id="example.com",
            type="master",
            ttl=None,
            domain="example.com",
            extra={},
            driver=self,
        )
        self.test_zone = Zone(
            id="test.com",
            type="master",
            ttl=None,
            domain="test.com",
            extra={},
            driver=self,
        )
        self.test_record = Record(
            id="A",
            type=RecordType.A,
            name="test.com",
            zone=self.test_zone,
            data="127.0.0.1",
            driver=self,
            extra={},
        )

    def test_list_zones_empty(self):
        NsOneMockHttp.type = "EMPTY_ZONES_LIST"
        zones = self.driver.list_zones()

        self.assertEqual(zones, [])

    def test_list_zones_success(self):
        zones = self.driver.list_zones()

        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/zones")

        self.assertEqual(len(zones), 2)

        zone = zones[0]
        self.assertEqual(zone.id, "example.com")
        self.assertIsNone(zone.type)
        self.assertEqual(zone.domain, "example.com")
        self.assertEqual(zone.ttl, 3600)

        zone = zones[1]
        self.assertEqual(zone.id, "nsoneisgreat.com")
        self.assertIsNone(zone.type)
        self.assertEqual(zone.domain, "nsoneisgreat.com")
        self.assertEqual(zone.ttl, 3600)

    def test_delete_zone_zone_does_not_exist(self):
        NsOneMockHttp.type = "DELETE_ZONE_ZONE_DOES_NOT_EXIST"

        try:
            self.driver.delete_zone(zone=self.test_zone)
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, self.test_zone.id)
        else:
            self.fail("Exception was not thrown")

    def test_delete_zone_success(self):
        NsOneMockHttp.type = "DELETE_ZONE_SUCCESS"
        status = self.driver.delete_zone(zone=self.test_zone)

        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, "/v1/zones/test.com")

        self.assertTrue(status)

    def test_get_zone_zone_does_not_exist(self):
        NsOneMockHttp.type = "GET_ZONE_ZONE_DOES_NOT_EXIST"
        try:
            self.driver.get_zone(zone_id="zonedoesnotexist.com")
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, "zonedoesnotexist.com")
        else:
            self.fail("Exception was not thrown")

    def test_get_zone_success(self):
        NsOneMockHttp.type = "GET_ZONE_SUCCESS"
        zone = self.driver.get_zone(zone_id="example.com")

        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/zones/example.com")

        self.assertEqual(zone.id, "example.com")
        self.assertEqual(zone.domain, "example.com")
        self.assertIsNone(zone.type),
        self.assertEqual(zone.ttl, 3600)

    def test_create_zone_success(self):
        NsOneMockHttp.type = "CREATE_ZONE_SUCCESS"
        zone = self.driver.create_zone(domain="newzone.com")

        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.method, "PUT")
        self.assertEqual(sent.url, "/v1/zones/newzone.com")
        self.assertEqual(sent.json["zone"], "newzone.com")

        self.assertEqual(zone.id, "newzone.com")
        self.assertEqual(zone.domain, "newzone.com")
        self.assertIsNone(zone.type),
        self.assertEqual(zone.ttl, 3600)

    def test_create_zone_zone_already_exists(self):
        NsOneMockHttp.type = "CREATE_ZONE_ZONE_ALREADY_EXISTS"

        try:
            self.driver.create_zone(domain="newzone.com")
        except ZoneAlreadyExistsError as e:
            self.assertEqual(e.zone_id, "newzone.com")
        else:
            self.fail("Exception was not thrown")

    def test_get_record_record_does_not_exist(self):
        NsOneMockHttp.type = "GET_RECORD_DOES_NOT_EXIST"

        try:
            self.driver.get_record(zone_id="example.com", record_id="A")
        except RecordDoesNotExistError as e:
            self.assertEqual(e.record_id, "A")
        else:
            self.fail("Exception was not thrown")

    def test_get_record_success(self):
        NsOneMockHttp.type = "GET_RECORD_SUCCESS"
        record = self.driver.get_record(zone_id="example.com", record_id="A:www")

        # [0] /v1/zones/example.com
        # [1] /v1/zones/example.com/www.example.com/A
        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/zones/example.com/www.example.com/A")

        self.assertEqual(record.id, "A:www")
        self.assertEqual(record.hostname, "www.example.com")
        self.assertEqual(record.data, ["1.1.1.1"])
        self.assertEqual(record.type, RecordType.A)

    def test_get_record_legacy_id_with_zone_suffix(self):
        NsOneMockHttp.type = "GET_RECORD_SUCCESS"
        with self.assertRaises(RecordDoesNotExistError):
            self.driver.get_record(zone_id="example.com", record_id="A:www.example.com")
        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.url, "/v1/zones/example.com/www.example.com.example.com/A")

    def test_record_id_round_trips_relative_name_ending_in_zone(self):
        provider_record = {
            "id": "long-relative-record",
            "type": "A",
            "domain": "www.example.com.example.com",
            "zone": "example.com",
            "answers": [{"answer": ["192.0.2.1"]}],
        }
        record_id = self.driver.to_default_id(
            self.example_zone, provider_record["domain"], RecordType.A
        )
        original_request = self.driver.connection.request
        requests = []

        def request(action, *args, **kwargs):
            if action.endswith("/www.example.com.example.com/A"):
                requests.append(action)
                return SimpleNamespace(parse_body=lambda: provider_record)
            return original_request(action, *args, **kwargs)

        self.driver.connection.request = request
        NsOneMockHttp.type = "GET_ZONE_SUCCESS"
        for lookup_id in (record_id, "A:www.example.com"):
            with self.subTest(lookup_id=lookup_id):
                record = self.driver.get_record("example.com", lookup_id)
                self.assertEqual(record.name, "www.example.com")
                self.assertEqual(record.hostname, "www.example.com.example.com")
                if lookup_id == record_id:
                    self.assertEqual(record.id, record_id)
        self.assertEqual(len(requests), 2)
        self.assertTrue(
            all(
                action == "/v1/zones/example.com/www.example.com.example.com/A"
                for action in requests
            )
        )

    def test_list_records_zone_does_not_exist(self):
        NsOneMockHttp.type = "LIST_RECORDS_ZONE_DOES_NOT_EXIST"

        try:
            self.driver.list_records(zone=self.test_zone)
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, self.test_zone.id)
        else:
            self.fail("Exception was not thrown")

    def test_list_records_empty(self):
        NsOneMockHttp.type = "LIST_RECORDS_EMPTY"
        records = self.driver.list_records(zone=self.test_zone)

        self.assertEqual(records, [])

    def test_list_records_success(self):
        NsOneMockHttp.type = "LIST_RECORDS_SUCCESS"
        records = self.driver.list_records(zone=self.example_zone)

        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/zones/example.com")

        self.assertEqual(len(records), 2)

        arecord = records[1]
        self.assertEqual(arecord.id, "A:www")
        self.assertEqual(arecord.hostname, "www.example.com")
        self.assertEqual(arecord.type, RecordType.A)
        self.assertEqual(arecord.data, ["1.2.3.4"])

    def test_create_record_success(self):
        NsOneMockHttp.type = "CREATE_RECORD_SUCCESS"
        arecord = self.driver.create_record(
            self.test_record.name,
            self.test_record.zone,
            self.test_record.type,
            self.test_record.data,
            self.test_record.extra,
        )

        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.method, "PUT")
        self.assertEqual(sent.url, "/v1/zones/test.com/test.com/A")
        self.assertEqual(sent.json["zone"], "test.com")
        self.assertEqual(sent.json["domain"], "test.com")
        self.assertEqual(sent.json["type"], "A")
        self.assertIn({"answer": ["127.0.0.1"]}, sent.json["answers"])

        self.assertEqual(arecord.id, "A:")
        self.assertEqual(arecord.hostname, "test.com")
        self.assertEqual(arecord.type, RecordType.A)
        self.assertEqual(arecord.data, ["127.0.0.1"])

    def test_create_mx_record_priority(self):
        NsOneMockHttp.type = "CREATE_RECORD_SUCCESS"

        for kwargs, priority in (({}, 10), ({"extra": {"priority": 0}}, 0)):
            with self.subTest(kwargs=kwargs):
                record = self.driver.create_record(
                    "", self.test_zone, RecordType.MX, "mail.test.com", **kwargs
                )

                sent = NsOneMockHttp.history.pop()
                self.assertEqual(sent.url, "/v1/zones/test.com/test.com/MX")
                self.assertEqual(sent.json["answers"], [{"answer": [priority, "mail.test.com"]}])
                self.assertEqual(record.type, RecordType.MX)
                self.assertEqual(record.data, [priority, "mail.test.com"])

    def test_create_record_already_exists(self):
        NsOneMockHttp.type = "CREATE_RECORD_ALREADY_EXISTS"
        try:
            self.driver.create_record(
                self.test_record.name,
                self.test_record.zone,
                self.test_record.type,
                self.test_record.data,
                self.test_record.extra,
            )
        except RecordAlreadyExistsError as err:
            self.assertEqual(err.value, "record already exists")
        else:
            self.fail("Exception was not thrown")

    def test_create_record_zone_not_found(self):
        NsOneMockHttp.type = "CREATE_RECORD_ZONE_NOT_FOUND"
        try:
            self.driver.create_record(
                self.test_record.name,
                self.test_record.zone,
                self.test_record.type,
                self.test_record.data,
                self.test_record.extra,
            )
        except NsOneException as err:
            self.assertEqual(err.message, "zone not found")
        else:
            self.fail("Exception was not thrown")

    def test_delete_record_record_does_not_exist(self):
        NsOneMockHttp.type = "DELETE_RECORD_RECORD_DOES_NOT_EXIST"

        try:
            self.driver.delete_record(record=self.test_record)
        except RecordDoesNotExistError as e:
            self.assertEqual(e.record_id, self.test_record.id)
        else:
            self.fail("Exception was not thrown")

    def test_delete_record_success(self):
        NsOneMockHttp.type = "DELETE_RECORD_SUCCESS"
        status = self.driver.delete_record(record=self.test_record)

        sent = NsOneMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, "/v1/zones/test.com/test.com/A")

        self.assertTrue(status)

    def test_update_record_without_arguments_preserves_identity_and_answers(self):
        zone = Zone(
            id="example.com", type="master", ttl=None, domain="example.com", driver=self.driver
        )
        record = Record(
            id="A:www",
            type=RecordType.A,
            name="www.example.com",
            data=["1.1.1.1"],
            zone=zone,
            driver=self.driver,
        )
        response_item = {
            "id": "record-id",
            "domain": "www.example.com",
            "zone": "example.com",
            "type": "A",
            "answers": [{"answer": ["1.1.1.1"]}],
        }
        response = SimpleNamespace(parse_body=lambda: response_item)

        with patch.object(self.driver.connection, "request", return_value=response) as request:
            updated = self.driver.update_record(record)

        self.assertEqual(
            request.call_args.kwargs["action"], "/v1/zones/example.com/www.example.com/A"
        )
        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(payload["answers"], [{"answer": ["1.1.1.1"]}])
        self.assertEqual(updated.hostname, "www.example.com")
        self.assertEqual(updated.data, ["1.1.1.1"])

    def test_partial_update_preserves_all_answer_objects(self):
        answers = [
            {"answer": ["192.0.2.1"], "region": "us-east"},
            {"answer": ["192.0.2.2"], "region": "us-west"},
        ]
        item = {
            "id": "record-id",
            "domain": "www.example.com",
            "zone": "example.com",
            "type": "A",
            "answers": answers,
        }
        record = self.driver._to_record(item, self.example_zone)
        response = SimpleNamespace(parse_body=lambda: item)

        with patch.object(self.driver.connection, "request", return_value=response) as request:
            self.driver.update_record(record, extra={"ttl": 600})

        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(payload["answers"], answers)
        self.assertEqual(payload["ttl"], 600)


class NsOneMockHttp(MockHttp):
    fixtures = DNSFileFixtures("nsone")
    keep_history = True

    def _v1_zones_example_com_www_example_com_example_com_A_GET_RECORD_SUCCESS(
        self, method, url, body, headers
    ):
        return self._v1_zones_example_com_www_example_com_A_GET_RECORD_SUCCESS(
            method, url, body, headers
        )

    def _v1_zones_EMPTY_ZONES_LIST(self, method, url, body, headers):
        body = self.fixtures.load("empty_zones_list.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones(self, method, url, body, headers):
        body = self.fixtures.load("list_zones.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_example_com_GET_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_zonedoesnotexist_com_GET_ZONE_ZONE_DOES_NOT_EXIST(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("zone_does_not_exist.json")

        return 404, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_DELETE_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("delete_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_DELETE_ZONE_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_newzone_com_CREATE_ZONE_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("create_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_newzone_com_CREATE_ZONE_ZONE_ALREADY_EXISTS(self, method, url, body, headers):
        body = self.fixtures.load("zone_already_exists.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_example_com_LIST_RECORDS_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_LIST_RECORDS_EMPTY(self, method, url, body, headers):
        body = self.fixtures.load("list_records_empty.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_LIST_RECORDS_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_test_com_A_DELETE_RECORD_RECORD_DOES_NOT_EXIST(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("record_does_not_exist.json")

        return 404, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_test_com_A_DELETE_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("delete_record_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_example_com_www_example_com_A_GET_RECORD_SUCCESS(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("get_record_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_example_com_GET_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("get_zone_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_example_com_example_com_A_GET_RECORD_DOES_NOT_EXIST(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("record_does_not_exist.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_example_com_GET_RECORD_DOES_NOT_EXIST(self, method, url, body, headers):
        return self._v1_zones_example_com_GET_RECORD_SUCCESS(method, url, body, headers)

    def _v1_zones_test_com_test_com_MX_CREATE_RECORD_SUCCESS(self, method, url, body, headers):
        # The API returns the record it was sent
        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_test_com_A_CREATE_RECORD_SUCCESS(self, method, url, body, headers):
        body = self.fixtures.load("create_record_success.json")

        return httplib.OK, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_test_com_A_CREATE_RECORD_ALREADY_EXISTS(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("create_record_already_exists.json")

        return 404, body, {}, httplib.responses[httplib.OK]

    def _v1_zones_test_com_test_com_A_CREATE_RECORD_ZONE_NOT_FOUND(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("create_record_zone_not_found.json")

        return 404, body, {}, httplib.responses[httplib.OK]


class NsOneResponseStateLeakTests(unittest.TestCase):
    """
    Regression test: Response instances must not share the class-level
    errors/objects lists. Previously NsOneResponse appended to class-level lists,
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
        r1 = NsOneResponse(response=self._raw_response('{"records": []}'), connection=None)
        self.assertEqual(len(r1.objects), 1)
        r2 = NsOneResponse(response=self._raw_response('{"records": [1]}'), connection=None)
        self.assertEqual(len(r2.objects), 1)
        self.assertEqual(len(r1.objects), 1)

    def test_errors_do_not_leak_across_responses(self):
        with self.assertRaises(NsOneException):
            NsOneResponse(
                response=self._raw_response('{"message": "unauthorized"}'), connection=None
            )
        resp = NsOneResponse(response=self._raw_response('{"records": []}'), connection=None)
        self.assertTrue(resp.success())
        self.assertEqual(len(resp.errors), 0)


if __name__ == "__main__":
    sys.exit(unittest.main())

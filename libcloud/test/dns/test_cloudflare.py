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
from unittest.mock import patch

from libcloud.test import MockHttp, unittest
from libcloud.dns.types import RecordType, ZoneDoesNotExistError, RecordDoesNotExistError
from libcloud.utils.py3 import httplib, urlparse
from libcloud.common.types import LibcloudError
from libcloud.test.secrets import DNS_PARAMS_CLOUDFLARE
from libcloud.test.file_fixtures import DNSFileFixtures
from libcloud.dns.drivers.cloudflare import (
    ZONE_EXTRA_ATTRIBUTES,
    RECORD_EXTRA_ATTRIBUTES,
    TokenDNSConnection,
    CloudFlareDNSDriver,
    GlobalAPIKeyDNSConnection,
)


class CloudFlareDNSDriverTestCase(unittest.TestCase):
    def setUp(self):
        CloudFlareDNSDriver.connectionCls.conn_class = CloudFlareMockHttp
        CloudFlareDNSDriver.ZONES_PAGE_SIZE = 5
        CloudFlareDNSDriver.RECORDS_PAGE_SIZE = 5
        CloudFlareDNSDriver.MEMBERSHIPS_PAGE_SIZE = 5
        CloudFlareMockHttp.type = None
        CloudFlareMockHttp.use_param = "a"
        CloudFlareMockHttp.history.clear()
        self.driver = CloudFlareDNSDriver(*DNS_PARAMS_CLOUDFLARE)

    def test_auth_key(self):
        driver = CloudFlareDNSDriver("user@example.com", "key")
        self.assertEqual(driver.connectionCls, GlobalAPIKeyDNSConnection)

    def test_auth_token(self):
        driver = CloudFlareDNSDriver("sometoken")
        self.assertEqual(driver.connectionCls, TokenDNSConnection)

    def test_list_record_types(self):
        record_types = self.driver.list_record_types()
        self.assertEqual(len(record_types), 9)
        self.assertTrue(RecordType.A in record_types)
        # LOC is a Cloudflare-supported record type and must be advertised;
        # URL is not a DNS record type and must not be.
        self.assertTrue(RecordType.LOC in record_types)
        self.assertTrue(RecordType.URL not in record_types)

    def test_list_zones(self):
        zones = self.driver.list_zones()

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url.rsplit("?")[0], "/client/v4/zones")

        self.assertEqual(len(zones), 1)

        zone = zones[0]
        self.assertEqual(zone.id, "1234")
        self.assertEqual(zone.domain, "example.com")
        self.assertEqual(zone.type, "master")

        for attribute_name in ZONE_EXTRA_ATTRIBUTES:
            self.assertTrue(attribute_name in zone.extra)

    def test_get_record(self):
        record = self.driver.get_record("1234", "364797364")

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/client/v4/zones/1234/dns_records/364797364")

        self.assertEqual(record.id, "364797364")
        self.assertEqual(record.hostname, "example.com")
        self.assertEqual(record.type, "A")
        self.assertEqual(record.data, "192.30.252.153")

    def test_get_record_record_doesnt_exist(self):
        with self.assertRaises(RecordDoesNotExistError):
            self.driver.get_record("1234", "0000")

    def test_get_record_record_is_invalid(self):
        with self.assertRaises(LibcloudError):
            self.driver.get_record("1234", "invalid")

    def test_list_records(self):
        zone = self.driver.list_zones()[0]
        records = self.driver.list_records(zone=zone)

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url.rsplit("?")[0], f"/client/v4/zones/{zone.id}/dns_records")

        self.assertEqual(len(records), 11)

        record = records[0]
        self.assertEqual(record.id, "364797364")
        self.assertEqual(record.hostname, "example.com")
        self.assertEqual(record.type, "A")
        self.assertEqual(record.data, "192.30.252.153")
        self.assertEqual(record.extra["priority"], None)

        for attribute_name in RECORD_EXTRA_ATTRIBUTES:
            self.assertTrue(attribute_name in record.extra)

        record = records[4]
        self.assertEqual(record.id, "364982413")
        self.assertEqual(record.name, "yesyes")
        self.assertEqual(record.hostname, "yesyes.example.com")
        self.assertEqual(record.type, "CNAME")
        self.assertEqual(record.data, "verify.bing.com")

        for attribute_name in RECORD_EXTRA_ATTRIBUTES:
            self.assertTrue(attribute_name in record.extra)

        record = [r for r in records if r.type == "MX"][0]
        self.assertEqual(record.id, "78526")
        self.assertEqual(record.name, "foo.bar")
        self.assertEqual(record.hostname, "foo.bar.example.com")
        self.assertEqual(record.type, "MX")
        self.assertEqual(record.data, "aspmx3.googlemail.com")
        self.assertEqual(record.extra["priority"], 30)

        record = records[-1]
        self.assertEqual(record.id, "r8")
        self.assertEqual(record.name, "test1")
        self.assertEqual(record.hostname, "test1.example.com")
        self.assertEqual(record.type, "CAA")
        self.assertEqual(record.data, "0 issue test.example.com")

    def test_get_zone(self):
        zone = self.driver.get_zone(zone_id="1234")

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/client/v4/zones/1234")

        self.assertEqual(zone.id, "1234")
        self.assertEqual(zone.domain, "example.com")
        self.assertEqual(zone.type, "master")

    def test_get_zone_zone_doesnt_exist(self):
        with self.assertRaises(ZoneDoesNotExistError):
            self.driver.get_zone("0000")

    def test_get_zone_zone_is_invalid(self):
        with self.assertRaises(LibcloudError):
            self.driver.get_zone("invalid")

    def test_create_record(self):
        zone = self.driver.list_zones()[0]
        record = self.driver.create_record(
            name="test5",
            zone=zone,
            type=RecordType.A,
            data="127.0.0.3",
            extra={"proxied": True},
        )

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, f"/client/v4/zones/{zone.id}/dns_records")
        self.assertEqual(sent.json["type"], "A")
        self.assertEqual(sent.json["name"], "test5.example.com")
        self.assertEqual(sent.json["content"], "127.0.0.3")
        self.assertEqual(sent.json["proxied"], True)

        self.assertEqual(record.id, "412561327")
        self.assertEqual(record.hostname, "test5.example.com")
        self.assertEqual(record.type, "A")
        self.assertEqual(record.data, "127.0.0.3")

    def test_create_record_SSHFP_record_type(self):
        zone = self.driver.list_zones()[0]

        CloudFlareMockHttp.type = "sshfp_record_type"
        record = self.driver.create_record(
            name="test_sshfp", zone=zone, type=RecordType.SSHFP, data="2 1 ABCDEF12345"
        )

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, f"/client/v4/zones/{zone.id}/dns_records")
        self.assertEqual(sent.json["type"], "SSHFP")
        self.assertEqual(sent.json["name"], "test_sshfp.example.com")
        self.assertEqual(sent.json["content"], None)
        self.assertEqual(
            sent.json["data"], {"algorithm": "2", "type": "1", "fingerprint": "ABCDEF12345"}
        )

        self.assertEqual(record.id, "200")
        self.assertEqual(record.hostname, "test_sshfp.example.com")
        self.assertEqual(record.type, "SSHFP")
        self.assertEqual(record.data, "2 1 ABCDEF12345")

    def test_create_record_CAA_record_type(self):
        zone = self.driver.list_zones()[0]

        CloudFlareMockHttp.type = "caa_record_type"
        record = self.driver.create_record(
            name="test5", zone=zone, type=RecordType.CAA, data="0 issue caa.example.com"
        )

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, f"/client/v4/zones/{zone.id}/dns_records")
        self.assertEqual(sent.json["type"], "CAA")
        self.assertEqual(sent.json["name"], "test5.example.com")
        self.assertEqual(sent.json["content"], "0\tissue\tcaa.example.com")

        self.assertEqual(record.id, "412561327")
        self.assertEqual(record.hostname, "test5.example.com")
        self.assertEqual(record.type, "A")
        self.assertEqual(record.data, "127.0.0.3")

    def test_create_record_error_with_error_chain(self):
        zone = self.driver.list_zones()[0]

        CloudFlareMockHttp.type = "error_chain_error"

        expected_msg = (
            r".*1004: DNS Validation Error \(error chain: 9011: Length of content is invalid\)"
        )

        self.assertRaisesRegex(
            LibcloudError,
            expected_msg,
            self.driver.create_record,
            name="test5",
            zone=zone,
            type=RecordType.CAA,
            data="caa.foo.com",
        )

    def test_create_record_with_property_that_cant_be_set(self):
        zone = self.driver.list_zones()[0]

        record = self.driver.create_record(
            name="test5",
            zone=zone,
            type=RecordType.A,
            data="127.0.0.3",
            extra={"locked": True},
        )

        self.assertNotEqual(record.extra["locked"], True)

    def test_update_record(self):
        zone = self.driver.list_zones()[0]
        record = zone.list_records()[0]
        updated_record = self.driver.update_record(
            record=record,
            name="test6",
            type=RecordType.A,
            data="127.0.0.4",
            extra={"proxied": True},
        )

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "PUT")
        self.assertEqual(sent.url, f"/client/v4/zones/{zone.id}/dns_records/{record.id}")
        self.assertEqual(sent.json["type"], "A")
        self.assertEqual(sent.json["name"], "test6.example.com")
        self.assertEqual(sent.json["content"], "127.0.0.4")
        self.assertEqual(sent.json["proxied"], True)

        self.assertEqual(updated_record.hostname, "test6.example.com")
        self.assertEqual(updated_record.type, "A")
        self.assertEqual(updated_record.data, "127.0.0.4")
        self.assertEqual(updated_record.extra["proxied"], True)

    def test_update_record_apex_without_name(self):
        zone = self.driver.list_zones()[0]
        record = zone.list_records()[0]
        self.assertEqual(record.name, "")

        self.driver.update_record(record=record, extra={"ttl": 180})

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "PUT")
        self.assertEqual(sent.json["name"], "example.com")
        self.assertEqual(sent.json["content"], record.data)
        self.assertEqual(sent.json["ttl"], 180)

    def test_data_only_update_preserves_existing_ttl(self):
        zone = self.driver.list_zones()[0]
        record = zone.list_records()[0]
        record.ttl = 300
        response = type(
            "Response",
            (),
            {
                "object": {
                    "result": {
                        "id": record.id,
                        "name": record.hostname,
                        "type": record.type,
                        "content": "192.0.2.99",
                        "ttl": 300,
                    }
                }
            },
        )()
        with patch.object(self.driver.connection, "request", return_value=response) as request:
            self.driver.update_record(record, data="192.0.2.99")

        self.assertEqual(request.call_args.kwargs["data"]["ttl"], 300)

    def test_update_mx_preserves_priority_when_only_ttl_changes(self):
        zone = self.driver.list_zones()[0]
        record = next(item for item in self.driver.list_records(zone) if item.type == RecordType.MX)
        priority = record.extra["priority"]

        response = type(
            "Response",
            (),
            {
                "object": {
                    "result": {
                        "id": record.id,
                        "name": record.hostname,
                        "type": "MX",
                        "content": record.data,
                        "priority": priority,
                    }
                }
            },
        )()
        with patch.object(self.driver.connection, "request", return_value=response) as request:
            self.driver.update_record(record, extra={"ttl": 180})

        self.assertEqual(request.call_args.kwargs["data"]["priority"], priority)

    def test_create_record_apex_with_none_name(self):
        zone = self.driver.list_zones()[0]
        self.driver.create_record(
            name=None,
            zone=zone,
            type=RecordType.MX,
            data="aspmx.l.google.com",
            extra={"priority": 10},
        )
        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.json["name"], "example.com")
        self.assertEqual(sent.json["content"], "aspmx.l.google.com")
        self.assertEqual(sent.json["priority"], 10)

    def test_update_apex_with_explicit_empty_name_and_top_level_attributes(self):
        zone = self.driver.list_zones()[0]
        record = zone.list_records()[0]
        self.driver.update_record(
            record=record, name=record.name, data="192.0.2.3", extra={"proxied": True, "ttl": 120}
        )
        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.json["name"], "example.com")
        self.assertEqual(sent.json["proxied"], True)
        self.assertEqual(sent.json["ttl"], 120)
        self.assertNotIn("extra", sent.json)

    def test_update_with_explicit_existing_relative_name_keeps_owner(self):
        zone = self.driver.list_zones()[0]
        record = zone.list_records()[0]
        record.name = "www.example.com"
        self.driver.update_record(record=record, name=record.name, data="192.0.2.2")
        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.json["name"], "www.example.com.example.com")

    def test_update_record_with_property_that_cant_be_updated(self):
        zone = self.driver.list_zones()[0]
        record = zone.list_records()[0]

        updated_record = self.driver.update_record(
            record=record, data="127.0.0.4", extra={"locked": True}
        )

        self.assertNotEqual(updated_record.extra["locked"], True)

    def test_delete_record(self):
        zone = self.driver.list_zones()[0]
        record = zone.list_records()[0]
        result = self.driver.delete_record(record=record)

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, f"/client/v4/zones/{zone.id}/dns_records/{record.id}")

        self.assertTrue(result)

    def test_delete_zone(self):
        zone = self.driver.list_zones()[0]
        result = self.driver.delete_zone(zone=zone)

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, f"/client/v4/zones/{zone.id}")

        self.assertTrue(result)

    def test_create_zone(self):
        zone = self.driver.create_zone(domain="example2.com", extra={"jump_start": False})

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/client/v4/zones")
        self.assertEqual(sent.json["type"], "full")
        self.assertEqual(sent.json["name"], "example2.com")
        self.assertEqual(sent.json["jump_start"], False)

        self.assertEqual(zone.id, "6789")
        self.assertEqual(zone.domain, "example2.com")

    def test_create_zone_with_explicit_account(self):
        zone = self.driver.create_zone(
            domain="example2.com", extra={"account": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
        )
        self.assertEqual(zone.id, "6789")
        self.assertEqual(zone.domain, "example2.com")

    def test_update_zone(self):
        zone = self.driver.list_zones()[0]

        updated_zone = self.driver.update_zone(zone=zone, domain="", extra={"paused": True})

        sent = CloudFlareMockHttp.history.pop()
        self.assertEqual(sent.method, "PATCH")
        self.assertEqual(sent.url, f"/client/v4/zones/{zone.id}")
        self.assertEqual(sent.json["paused"], True)

        self.assertEqual(zone.id, updated_zone.id)
        self.assertEqual(zone.domain, updated_zone.domain)
        self.assertEqual(zone.type, updated_zone.type)
        self.assertEqual(zone.ttl, updated_zone.ttl)

        for key in set(zone.extra) | set(updated_zone.extra):
            if key in ("paused", "modified_on"):
                self.assertNotEqual(zone.extra[key], updated_zone.extra[key])
            else:
                self.assertEqual(zone.extra[key], updated_zone.extra[key])

    def test_update_zone_with_property_that_cant_be_updated(self):
        zone = self.driver.list_zones()[0]

        updated_zone = self.driver.update_zone(zone, domain="", extra={"owner": "owner"})

        self.assertEqual(zone, updated_zone)

    def test_update_zone_with_no_property(self):
        zone = self.driver.list_zones()[0]

        updated_zone = self.driver.update_zone(zone, domain="", extra=None)

        self.assertEqual(zone, updated_zone)

    def test_update_zone_with_more_than_one_property(self):
        zone = self.driver.list_zones()[0]

        updated_zone = self.driver.update_zone(
            zone, domain="", extra={"paused": True, "plan": None}
        )

        self.assertEqual(zone, updated_zone)

    def test_caa_normalize_record_data_for_api(self):
        content, data = self.driver._normalize_record_data_for_api(
            RecordType.CAA, "0 issue foo.bar"
        )
        self.assertEqual(content, "0\tissue\tfoo.bar")
        self.assertEqual(data, {})

    def test_sshfp_normalize_record_data_for_api(self):
        content, data = self.driver._normalize_record_data_for_api(
            RecordType.SSHFP, "2 1 ABCDEF12345"
        )
        self.assertIsNone(content)
        self.assertEqual(data, {"algorithm": "2", "type": "1", "fingerprint": "ABCDEF12345"})

    def test_normalize_record_data_from_apu(self):
        result = self.driver._normalize_record_data_from_api(RecordType.CAA, "0\tissue\tfoo.bar")
        self.assertEqual(result, "0 issue foo.bar")


class CloudFlareMockHttp(MockHttp, unittest.TestCase):
    fixtures = DNSFileFixtures("cloudflare")
    keep_history = True

    def _client_v4_memberships(self, method, url, body, headers):
        if method not in {"GET"}:
            raise AssertionError("Unsupported method")

        body = self.fixtures.load("memberships_{}.json".format(method))

        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _client_v4_zones(self, method, url, body, headers):
        if method not in {"GET", "POST"}:
            raise AssertionError("Unsupported method")

        body = self.fixtures.load("zones_{}.json".format(method))

        return (httplib.BAD_REQUEST, body, {}, httplib.responses[httplib.BAD_REQUEST])

    def _client_v4_zones_1234(self, method, url, body, headers):
        if method not in {"GET", "PATCH", "DELETE"}:
            raise AssertionError("Unsupported method")

        body = self.fixtures.load("zone_{}.json".format(method))

        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _client_v4_zones_0000(self, method, url, body, headers):
        if method not in {"GET"}:
            raise AssertionError("Unsupported method")

        body = self.fixtures.load("zone_{}_404.json".format(method))

        return (httplib.NOT_FOUND, body, {}, httplib.responses[httplib.NOT_FOUND])

    def _client_v4_zones_invalid(self, method, url, body, headers):
        if method not in {"GET"}:
            raise AssertionError("Unsupported method")

        body = self.fixtures.load("zone_{}_400.json".format(method))

        return (httplib.BAD_REQUEST, body, {}, httplib.responses[httplib.BAD_REQUEST])

    def _client_v4_zones_1234_dns_records(self, method, url, body, headers):
        if method not in {"GET", "POST"}:
            raise AssertionError("Unsupported method")

        url = urlparse.urlparse(url)
        if method == "GET" and url.query:
            query = urlparse.parse_qs(url.query)
            page = query["page"][0]
            body = self.fixtures.load("records_{}_{}.json".format(method, page))
        else:
            body = self.fixtures.load("records_{}.json".format(method))

        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _client_v4_zones_1234_dns_records_caa_record_type(self, method, url, body, headers):
        if method not in ["POST"]:
            raise AssertionError("Unsupported method: %s" % (method))

        url = urlparse.urlparse(url)
        # Verify record data has been correctly normalized
        body = json.loads(body)
        self.assertEqual(body["content"], "0\tissue\tcaa.example.com")

        body = self.fixtures.load("records_{}.json".format(method))

        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _client_v4_zones_1234_dns_records_sshfp_record_type(self, method, url, body, headers):
        if method not in ["POST"]:
            raise AssertionError("Unsupported method: %s" % (method))

        url = urlparse.urlparse(url)
        # Verify record data has been correctly normalized
        body = json.loads(body)
        expected_data = {"algorithm": "2", "type": "1", "fingerprint": "ABCDEF12345"}
        self.assertEqual(body["data"], expected_data)

        body = self.fixtures.load("records_{}_sshfp.json".format(method))

        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _client_v4_zones_1234_dns_records_error_chain_error(self, method, url, body, headers):
        if method not in ["POST"]:
            raise AssertionError("Unsupported method: %s" % (method))

        body = self.fixtures.load("error_with_error_chain.json")

        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _client_v4_zones_1234_dns_records_0000(self, method, url, body, headers):
        if method not in {"GET"}:
            raise AssertionError("Unsupported method")

        body = self.fixtures.load("record_{}_404.json".format(method))

        return (httplib.NOT_FOUND, body, {}, httplib.responses[httplib.NOT_FOUND])

    def _client_v4_zones_1234_dns_records_invalid(self, method, url, body, headers):
        if method not in {"GET"}:
            raise AssertionError("Unsupported method")

        body = self.fixtures.load("record_{}_400.json".format(method))

        return (httplib.BAD_REQUEST, body, {}, httplib.responses[httplib.BAD_REQUEST])

    def _client_v4_zones_1234_dns_records_364797364(self, method, url, body, headers):
        if method not in {"GET", "PUT", "DELETE"}:
            raise AssertionError("Unsupported method")

        body = self.fixtures.load("record_{}.json".format(method))

        return (httplib.OK, body, {}, httplib.responses[httplib.OK])


if __name__ == "__main__":
    sys.exit(unittest.main())

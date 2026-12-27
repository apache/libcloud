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

import re
import sys
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from libcloud.test import MockHttp
from libcloud.dns.base import Zone, Record
from libcloud.dns.types import RecordType, ZoneDoesNotExistError, RecordDoesNotExistError
from libcloud.utils.py3 import httplib
from libcloud.test.secrets import DNS_PARAMS_ROUTE53
from libcloud.test.file_fixtures import DNSFileFixtures
from libcloud.dns.drivers.route53 import Route53DNSDriver


class Route53Tests(unittest.TestCase):
    def setUp(self):
        Route53DNSDriver.connectionCls.conn_class = Route53MockHttp
        Route53MockHttp.type = None
        Route53MockHttp.history.clear()
        self.driver = Route53DNSDriver(*DNS_PARAMS_ROUTE53)

    def test_list_record_types(self):
        record_types = self.driver.list_record_types()
        self.assertEqual(len(record_types), 10)
        self.assertTrue(RecordType.A in record_types)

    def test_list_zones(self):
        zones = self.driver.list_zones()

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone")

        self.assertEqual(len(zones), 5)

        zone = zones[0]
        self.assertEqual(zone.id, "47234")
        self.assertEqual(zone.type, "master")
        self.assertEqual(zone.domain, "t.com")

    def test_list_records(self):
        zone = self.driver.list_zones()[0]
        records = self.driver.list_records(zone=zone)

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone/47234/rrset")

        self.assertEqual(len(records), 10)

        record = records[1]
        self.assertEqual(record.name, "www")
        self.assertEqual(record.fqdn, "www.t.com.")
        self.assertEqual(record.id, "A:www")
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.data, "208.111.35.173")
        self.assertEqual(record.extra["ttl"], 86400)

        record = records[3]
        self.assertEqual(record.type, RecordType.MX)
        self.assertEqual(record.data, "ASPMX.L.GOOGLE.COM.")
        self.assertEqual(record.extra["priority"], 1)

        record = records[4]
        self.assertEqual(record.type, RecordType.MX)
        self.assertEqual(record.data, "ALT1.ASPMX.L.GOOGLE.COM.")
        self.assertEqual(record.extra["priority"], 5)

        record = records[8]
        self.assertEqual(record.type, RecordType.SRV)
        self.assertEqual(record.data, "xmpp-server.example.com.")
        self.assertEqual(record.extra["priority"], 1)
        self.assertEqual(record.extra["weight"], 10)
        self.assertEqual(record.extra["port"], 5269)

    def test_get_zone(self):
        zone = self.driver.get_zone(zone_id="47234")
        self.assertEqual(zone.id, "47234")
        self.assertEqual(zone.type, "master")
        self.assertEqual(zone.domain, "t.com")

    def test_get_record(self):
        record = self.driver.get_record(zone_id="47234", record_id="CNAME:wibble")

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone/47234/rrset")
        self.assertIn("wibble.t.com", sent.query["name"])
        self.assertIn("CNAME", sent.query["type"])

        self.assertEqual(record.name, "wibble")
        self.assertEqual(record.type, RecordType.CNAME)
        self.assertEqual(record.data, "t.com")

    def test_list_records_zone_does_not_exist(self):
        zone = self.driver.list_zones()[0]

        Route53MockHttp.type = "ZONE_DOES_NOT_EXIST"

        try:
            self.driver.list_records(zone=zone)
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, zone.id)
        else:
            self.fail("Exception was not thrown")

    def test_get_zone_does_not_exist(self):
        Route53MockHttp.type = "ZONE_DOES_NOT_EXIST"

        try:
            self.driver.get_zone(zone_id="47234")
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, "47234")
        else:
            self.fail("Exception was not thrown")

    def test_get_record_zone_does_not_exist(self):
        Route53MockHttp.type = "ZONE_DOES_NOT_EXIST"

        try:
            self.driver.get_record(zone_id="4444", record_id="28536")
        except ZoneDoesNotExistError:
            pass
        else:
            self.fail("Exception was not thrown")

    def test_get_record_record_does_not_exist(self):
        Route53MockHttp.type = "RECORD_DOES_NOT_EXIST"

        rid = "CNAME:doesnotexist.t.com"
        try:
            self.driver.get_record(zone_id="47234", record_id=rid)
        except RecordDoesNotExistError:
            pass
        else:
            self.fail("Exception was not thrown")

    def test_create_zone(self):
        zone = self.driver.create_zone(domain="t.com", type="master", ttl=None, extra=None)

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone")
        xml = sent.body.decode()
        self.assertIn("<Name>t.com</Name>", xml)

        self.assertEqual(zone.id, "47234")
        self.assertEqual(zone.domain, "t.com")

    def test_create_record(self):
        zone = self.driver.list_zones()[0]
        record = self.driver.create_record(
            name="www", zone=zone, type=RecordType.A, data="127.0.0.1", extra={"ttl": 0}
        )

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone/47234/rrset")
        xml = sent.body.decode()
        self.assertIn("<Action>CREATE</Action>", xml)
        self.assertIn("<Name>www.t.com</Name>", xml)
        self.assertIn("<Type>A</Type>", xml)
        self.assertIn("<Value>127.0.0.1</Value>", xml)
        self.assertIn("<TTL>0</TTL>", xml)

        self.assertEqual(record.id, "A:www")
        self.assertEqual(record.name, "www")
        self.assertEqual(record.zone, zone)
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.data, "127.0.0.1")

    def test_create_record_zone_name(self):
        zone = self.driver.list_zones()[0]
        record = self.driver.create_record(
            name="", zone=zone, type=RecordType.A, data="127.0.0.1", extra={"ttl": 0}
        )

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone/47234/rrset")
        xml = sent.body.decode()
        self.assertIn("<Action>CREATE</Action>", xml)
        self.assertIn("<Name>t.com</Name>", xml)
        self.assertIn("<Type>A</Type>", xml)
        self.assertIn("<Value>127.0.0.1</Value>", xml)
        self.assertIn("<TTL>0</TTL>", xml)

        self.assertEqual(record.id, "A:")
        self.assertEqual(record.name, "")
        self.assertEqual(record.zone, zone)
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.data, "127.0.0.1")

    def test_create_TXT_record(self):
        """
        Check that TXT records are created in quotes
        """
        zone = self.driver.list_zones()[0]
        record = self.driver.create_record(name="", zone=zone, type=RecordType.TXT, data="test")
        self.assertEqual(record.id, "TXT:")
        self.assertEqual(record.name, "")
        self.assertEqual(record.zone, zone)
        self.assertEqual(record.type, RecordType.TXT)
        self.assertEqual(record.data, '"test"')

    def test_create_TXT_record_quoted(self):
        """
        Check that TXT values already quoted are not changed
        """
        zone = self.driver.list_zones()[0]
        record = self.driver.create_record(name="", zone=zone, type=RecordType.TXT, data='"test"')
        self.assertEqual(record.id, "TXT:")
        self.assertEqual(record.name, "")
        self.assertEqual(record.zone, zone)
        self.assertEqual(record.type, RecordType.TXT)
        self.assertEqual(record.data, '"test"')

    def test_create_SPF_record(self):
        """
        Check that SPF records are created in quotes
        """
        zone = self.driver.list_zones()[0]
        record = self.driver.create_record(name="", zone=zone, type=RecordType.SPF, data="test")
        self.assertEqual(record.id, "SPF:")
        self.assertEqual(record.name, "")
        self.assertEqual(record.zone, zone)
        self.assertEqual(record.type, RecordType.SPF)
        self.assertEqual(record.data, '"test"')

    def test_create_SPF_record_quoted(self):
        """
        Check that SPF values already quoted are not changed
        """
        zone = self.driver.list_zones()[0]
        record = self.driver.create_record(name="", zone=zone, type=RecordType.SPF, data='"test"')
        self.assertEqual(record.id, "SPF:")
        self.assertEqual(record.name, "")
        self.assertEqual(record.zone, zone)
        self.assertEqual(record.type, RecordType.SPF)
        self.assertEqual(record.data, '"test"')

    def test_create_TXT_record_escaped(self):
        """
        Check that TXT record with quotes inside are escaped correctly
        """
        zone = self.driver.list_zones()[0]
        record = self.driver.create_record(
            name="", zone=zone, type=RecordType.TXT, data='test "with"'
        )
        self.assertEqual(record.id, "TXT:")
        self.assertEqual(record.name, "")
        self.assertEqual(record.zone, zone)
        self.assertEqual(record.type, RecordType.TXT)
        self.assertEqual(record.data, '"test "with""')

    def test_create_multi_value_record(self):
        zone = self.driver.list_zones()[0]
        records = self.driver.ex_create_multi_value_record(
            name="balancer",
            zone=zone,
            type=RecordType.A,
            data="127.0.0.1\n127.0.0.2",
            extra={"ttl": 0},
        )
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].id, "A:balancer")
        self.assertEqual(records[1].id, "A:balancer")
        self.assertEqual(records[0].name, "balancer")
        self.assertEqual(records[1].name, "balancer")
        self.assertEqual(records[0].zone, zone)
        self.assertEqual(records[1].zone, zone)
        self.assertEqual(records[0].type, RecordType.A)
        self.assertEqual(records[1].type, RecordType.A)
        self.assertEqual(records[0].data, "127.0.0.1")
        self.assertEqual(records[1].data, "127.0.0.2")

    def test_update_record(self):
        zone = self.driver.list_zones()[0]
        record = self.driver.list_records(zone=zone)[1]

        params = {
            "record": record,
            "name": "www",
            "type": RecordType.AAAA,
            "data": "::1",
            "extra": {"ttl": 0},
        }
        updated_record = self.driver.update_record(**params)

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone/47234/rrset")
        xml = sent.body.decode()
        self.assertIn("<Name>www.t.com</Name>", xml)
        self.assertIn("<Action>DELETE</Action>", xml)
        self.assertIn(f"<Type>{record.type}</Type>", xml)
        self.assertIn(f"<Value>{record.data}</Value>", xml)
        self.assertIn("<Action>CREATE</Action>", xml)
        self.assertIn("<Type>AAAA</Type>", xml)
        self.assertIn("<Value>::1</Value>", xml)
        self.assertIn("<TTL>0</TTL>", xml)

        self.assertEqual(record.data, "208.111.35.173")

        self.assertEqual(updated_record.id, "AAAA:www")
        self.assertEqual(updated_record.name, "www")
        self.assertEqual(updated_record.zone, record.zone)
        self.assertEqual(updated_record.type, RecordType.AAAA)
        self.assertEqual(updated_record.data, "::1")

    def test_update_keeps_zone_suffix_relative_name(self):
        zone = Zone(id="47234", domain="t.com", type="master", ttl=None, driver=self.driver)
        record = Record(
            id="A:www.t.com",
            name="www.t.com.t.com.",
            type=RecordType.A,
            data="192.0.2.1",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={"ttl": 300, "_multi_value": False},
        )
        self.driver.update_record(record, data="192.0.2.2")
        sent = Route53MockHttp.history.pop()
        xml = sent.body.decode()
        self.assertEqual(xml.count("<Name>www.t.com.t.com</Name>"), 2)

    def test_update_with_explicit_existing_relative_name_keeps_owner(self):
        zone = Zone(id="47234", domain="t.com", type="master", ttl=0, driver=self.driver)
        record = Record(
            id="A:www.t.com",
            name="www.t.com.t.com.",
            type=RecordType.A,
            data="192.0.2.1",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={"ttl": 300, "_multi_value": False},
        )
        self.driver.update_record(record, name=record.name, data="192.0.2.2")
        sent = Route53MockHttp.history.pop()
        xml = sent.body.decode()
        self.assertEqual(xml.count("<Name>www.t.com.t.com</Name>"), 2)

    def test_update_without_data_preserves_existing_content(self):
        zone = Zone(id="47234", domain="t.com", type="master", ttl=None, driver=self.driver)
        record = Record(
            id="A:www",
            name="www",
            type=RecordType.A,
            data="192.0.2.10",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={"ttl": 300, "_multi_value": False},
        )
        self.driver.update_record(record, extra={"ttl": 600})
        sent = Route53MockHttp.history.pop()
        xml = sent.body.decode()
        self.assertEqual(xml.count("<Value>192.0.2.10</Value>"), 2)

    def test_legacy_relative_id_preserves_zone_suffix_on_lookup(self):
        try:
            self.driver.get_record("47234", "A:www.t.com")
        except RecordDoesNotExistError:
            # The fixture does not contain this owner; the request path is the
            # contract under test.
            pass
        sent = Route53MockHttp.history[-1]
        self.assertEqual(sent.query["name"], ["www.t.com.t.com"])

    def test_record_id_round_trips_relative_name_ending_in_zone(self):
        zone = self.driver.get_zone("47234")
        owner = "www.t.com.t.com."
        record_id = self.driver.to_default_id(zone, owner, RecordType.A)
        response_body = ET.fromstring("""<ListResourceRecordSetsResponse
            xmlns="https://route53.amazonaws.com/doc/2012-02-29/">
              <ResourceRecordSets>
                <ResourceRecordSet>
                  <Name>www.t.com.t.com.</Name>
                  <Type>A</Type>
                  <TTL>300</TTL>
                  <ResourceRecords>
                    <ResourceRecord>
                      <Value>192.0.2.1</Value>
                    </ResourceRecord>
                  </ResourceRecords>
                </ResourceRecordSet>
              </ResourceRecordSets>
            </ListResourceRecordSetsResponse>""")
        original_request = self.driver.connection.request
        requests = []

        def request(action, *args, **kwargs):
            if "/rrset?" in action:
                requests.append(action)
                return SimpleNamespace(object=response_body)
            return original_request(action, *args, **kwargs)

        self.driver.connection.request = request
        for lookup_id in (record_id, "A:www.t.com"):
            with self.subTest(lookup_id=lookup_id):
                record = self.driver.get_record("47234", lookup_id)
                self.assertEqual(record.name, "www.t.com")
                self.assertEqual(record.hostname, "www.t.com.t.com")
                if lookup_id == record_id:
                    self.assertEqual(record.id, record_id)
        self.assertEqual(len(requests), 2)
        self.assertTrue(all("name=www.t.com.t.com" in action for action in requests))

    def test_delete_zone(self):
        zone = self.driver.list_zones()[0]
        status = self.driver.delete_zone(zone=zone)

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone/47234")

        self.assertTrue(status)

    def test_delete_zone_does_not_exist(self):
        zone = self.driver.list_zones()[0]

        Route53MockHttp.type = "ZONE_DOES_NOT_EXIST"

        try:
            self.driver.delete_zone(zone=zone)
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, zone.id)
        else:
            self.fail("Exception was not thrown")

    def test_delete_record_with_dotted_relative_name(self):
        zone = Zone(id="47234", domain="t.com", type="master", ttl=0, driver=self.driver)
        record = Record(
            id="A:www.t.com",
            name="www.t.com.t.com",
            type=RecordType.A,
            data="192.0.2.1",
            zone=zone,
            driver=self.driver,
            ttl=60,
            extra={"ttl": 60, "_multi_value": False},
        )
        self.driver.delete_record(record)
        xml = Route53MockHttp.history.pop().body.decode()
        self.assertIn("<Name>www.t.com.t.com</Name>", xml)

    def test_delete_record(self):
        zone = self.driver.list_zones()[0]
        record = self.driver.list_records(zone=zone)[0]
        status = self.driver.delete_record(record=record)

        sent = Route53MockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/2012-02-29/hostedzone/47234/rrset")
        xml = sent.body.decode()
        self.assertIn("<Action>DELETE</Action>", xml)
        self.assertIn("<Name>wibble.t.com</Name>", xml)
        self.assertIn("<Type>CNAME</Type>", xml)

        self.assertTrue(status)

    def test_update_multi_value_mx_preserves_priorities(self):
        zone = self.driver.list_zones()[0]
        records = [
            record for record in self.driver.list_records(zone=zone) if record.type == RecordType.MX
        ]
        record = records[0]
        Route53MockHttp.history.clear()

        self.driver.update_record(record=record, data="new.mx.example.com.")

        sent = Route53MockHttp.history.pop()
        values = re.findall(r"<Value>(.*?)</Value>", sent.body.decode())
        self.assertIn("1 new.mx.example.com.", values)
        self.assertIn("5 ALT1.ASPMX.L.GOOGLE.COM.", values)
        self.assertIn("5 ALT2.ASPMX.L.GOOGLE.COM.", values)
        delete_change = re.search(
            r"<Change>.*?<Action>DELETE</Action>.*?</Change>", sent.body.decode(), re.S
        )
        self.assertIsNotNone(delete_change)
        delete_values = re.findall(r"<Value>(.*?)</Value>", delete_change.group(0))
        self.assertEqual(
            delete_values,
            [
                "1 ASPMX.L.GOOGLE.COM.",
                "5 ALT1.ASPMX.L.GOOGLE.COM.",
                "5 ALT2.ASPMX.L.GOOGLE.COM.",
                "10 ASPMX2.GOOGLEMAIL.COM.",
                "10 ASPMX3.GOOGLEMAIL.COM.",
            ],
        )

    def test_ttl_only_update_preserves_mx_priority(self):
        zone = Zone(id="47234", domain="t.com", type="master", ttl=None, driver=self.driver)
        record = Record(
            id="MX:mail",
            name="mail",
            type=RecordType.MX,
            data="mx.example.com.",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={"ttl": 300, "priority": 10, "_multi_value": False},
        )
        self.driver.update_record(record, extra={"ttl": 600})
        values = re.findall(r"<Value>(.*?)</Value>", Route53MockHttp.history[-1].body.decode())
        self.assertEqual(values, ["10 mx.example.com.", "10 mx.example.com."])

    def test_update_type_change_drops_stale_mx_metadata(self):
        zone = Zone(id="47234", domain="t.com", type="master", ttl=300, driver=self.driver)
        record = Record(
            id="MX:mail",
            name="mail",
            type=RecordType.MX,
            data="mx.example.com.",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={"ttl": 300, "priority": 10, "_multi_value": False},
        )
        with mock.patch.object(self.driver, "_with_record_set_metadata", return_value=record):
            self.driver.update_record(record, type=RecordType.A, data="192.0.2.1")
        values = re.findall(r"<Value>(.*?)</Value>", Route53MockHttp.history[-1].body.decode())
        self.assertEqual(values, ["10 mx.example.com.", "192.0.2.1"])

    def test_srv_wire_value_restores_all_fields(self):
        self.assertEqual(
            self.driver._to_record_value(
                "service.example.com.", {"priority": 5, "weight": 10, "port": 443}
            ),
            "5 10 443 service.example.com.",
        )

    def test_srv_update_changeset_preserves_priority_weight_and_port(self):
        zone = Zone(id="47234", domain="t.com", type="master", ttl=300, driver=self.driver)
        record = Record(
            id="SRV:service",
            name="service",
            type=RecordType.SRV,
            data="old.example.com.",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={
                "ttl": 300,
                "priority": 5,
                "weight": 10,
                "port": 443,
                "_multi_value": False,
            },
        )
        with mock.patch.object(self.driver, "_with_record_set_metadata", return_value=record):
            self.driver.update_record(record, data="new.example.com.")

        values = re.findall(r"<Value>(.*?)</Value>", Route53MockHttp.history[-1].body.decode())
        self.assertEqual(values, ["5 10 443 old.example.com.", "5 10 443 new.example.com."])

    def test_delete_multi_value_dotted_relative_name_uses_record_hostname(self):
        zone = Zone(id="47234", domain="t.com", type="master", ttl=300, driver=self.driver)
        record = Record(
            id="A:www.t.com",
            name="www.t.com.t.com.",
            type=RecordType.A,
            data="192.0.2.1",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={"ttl": 300, "_multi_value": True, "_other_records": []},
        )
        self.driver._delete_multi_value_record(record)
        xml = Route53MockHttp.history[-1].body.decode()
        self.assertIn("<Name>www.t.com.t.com</Name>", xml)

    def test_delete_multi_value_record_preserves_siblings(self):
        zone = Zone(id="zone", domain="example.com", type="master", ttl=300, driver=self.driver)
        record = Record(
            id="A:www",
            name="www",
            type=RecordType.A,
            data="192.0.2.1",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={
                "ttl": 300,
                "_multi_value": True,
                "_other_records": [{"data": "192.0.2.2", "extra": {"ttl": 300}}],
            },
        )
        with mock.patch.object(
            self.driver.connection, "request", return_value=SimpleNamespace(status=200)
        ) as request:
            self.assertTrue(self.driver.delete_record(record))

        root = ET.fromstring(request.call_args.kwargs["data"])
        changes = root.findall(".//{*}Change")
        self.assertEqual([item.findtext("{*}Action") for item in changes], ["DELETE", "CREATE"])
        values = [[item.text for item in change.findall(".//{*}Value")] for change in changes]
        self.assertEqual(values[0], ["192.0.2.1", "192.0.2.2"])
        self.assertEqual(values[1], ["192.0.2.2"])

    def test_renaming_multi_value_record_keeps_siblings_at_old_name(self):
        zone = Zone(id="zone", domain="example.com", type="master", ttl=300, driver=self.driver)
        record = Record(
            id="A:www",
            name="www",
            type=RecordType.A,
            data="192.0.2.1",
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={
                "ttl": 300,
                "_multi_value": True,
                "_other_records": [{"data": "192.0.2.2", "extra": {"ttl": 300}}],
            },
        )
        with mock.patch.object(self.driver, "_with_record_set_metadata", return_value=record):
            with mock.patch.object(
                self.driver.connection, "request", return_value=SimpleNamespace(status=200)
            ) as request:
                self.driver.update_record(record, name="mail", data="192.0.2.3")

        root = ET.fromstring(request.call_args.kwargs["data"])
        changes = root.findall(".//{*}Change")
        names = [change.findtext(".//{*}Name") for change in changes]
        values = [[item.text for item in change.findall(".//{*}Value")] for change in changes]
        self.assertEqual(
            names,
            ["www.example.com", "www.example.com", "mail.example.com."],
        )
        self.assertEqual(values, [["192.0.2.1", "192.0.2.2"], ["192.0.2.2"], ["192.0.2.3"]])

    def test_delete_multi_value_record(self):
        zone = self.driver.list_zones()[0]
        records = [r for r in self.driver.list_records(zone=zone) if r.type == RecordType.MX]
        record = records[0]

        sent = {}
        original_request = self.driver.connection.request

        def record_request(uri, *args, **kwargs):
            if kwargs.get("method") == "POST":
                sent["data"] = kwargs.get("data")

            return original_request(uri, *args, **kwargs)

        self.driver.connection.request = record_request
        status = self.driver.delete_record(record=record)
        self.assertTrue(status)

        data = sent["data"]

        if not isinstance(data, str):
            data = data.decode("utf-8")

        changes = ET.fromstring(data).findall(".//{*}Change")
        self.assertEqual([change.findtext("{*}Action") for change in changes], ["DELETE", "CREATE"])
        self.assertEqual(
            [item.text for item in changes[0].findall(".//{*}Value")],
            [
                "1 ASPMX.L.GOOGLE.COM.",
                "5 ALT1.ASPMX.L.GOOGLE.COM.",
                "5 ALT2.ASPMX.L.GOOGLE.COM.",
                "10 ASPMX2.GOOGLEMAIL.COM.",
                "10 ASPMX3.GOOGLEMAIL.COM.",
            ],
        )
        self.assertEqual(
            [item.text for item in changes[1].findall(".//{*}Value")],
            [
                "5 ALT1.ASPMX.L.GOOGLE.COM.",
                "5 ALT2.ASPMX.L.GOOGLE.COM.",
                "10 ASPMX2.GOOGLEMAIL.COM.",
                "10 ASPMX3.GOOGLEMAIL.COM.",
            ],
        )

    def test_delete_multi_value_record_without_record_set_metadata(self):
        # Records which did not come from list_records()/get_record() (e.g. the
        # ones returned by create_record()) carry no _multi_value metadata, so
        # the record set has to be re-fetched for the DELETE to be valid.
        zone = self.driver.list_zones()[0]
        listed = [r for r in self.driver.list_records(zone=zone) if r.type == RecordType.MX][0]

        record = Record(
            id=listed.id,
            name=listed.name,
            type=listed.type,
            data=listed.data,
            zone=zone,
            driver=self.driver,
            ttl=listed.extra.get("ttl"),
            extra={"ttl": listed.extra.get("ttl"), "priority": listed.extra.get("priority")},
        )

        sent = {}
        original_request = self.driver.connection.request

        def record_request(uri, *args, **kwargs):
            if kwargs.get("method") == "POST":
                sent["data"] = kwargs.get("data")

            return original_request(uri, *args, **kwargs)

        self.driver.connection.request = record_request
        status = self.driver.delete_record(record=record)
        self.assertTrue(status)

        data = sent["data"]

        if not isinstance(data, str):
            data = data.decode("utf-8")

        changes = ET.fromstring(data).findall(".//{*}Change")
        self.assertEqual([change.findtext("{*}Action") for change in changes], ["DELETE", "CREATE"])
        self.assertEqual(
            sorted(item.text for item in changes[0].findall(".//{*}Value")),
            sorted(
                [
                    "1 ASPMX.L.GOOGLE.COM.",
                    "5 ALT1.ASPMX.L.GOOGLE.COM.",
                    "5 ALT2.ASPMX.L.GOOGLE.COM.",
                    "10 ASPMX2.GOOGLEMAIL.COM.",
                    "10 ASPMX3.GOOGLEMAIL.COM.",
                ]
            ),
        )
        self.assertEqual(
            sorted(item.text for item in changes[1].findall(".//{*}Value")),
            sorted(
                [
                    "5 ALT1.ASPMX.L.GOOGLE.COM.",
                    "5 ALT2.ASPMX.L.GOOGLE.COM.",
                    "10 ASPMX2.GOOGLEMAIL.COM.",
                    "10 ASPMX3.GOOGLEMAIL.COM.",
                ]
            ),
        )

    def test_delete_multi_value_record_at_zone_apex(self):
        # A record with an empty name (zone apex) must be deleted with the
        # zone domain as the record set name.
        zone = self.driver.list_zones()[0]
        record = Record(
            id="A:@",
            name="",
            type=RecordType.A,
            data="1.2.3.4",
            zone=zone,
            driver=self.driver,
            extra={
                "_multi_value": True,
                "_other_records": [{"data": "5.6.7.8", "extra": {}}],
            },
        )

        sent = {}
        original_request = self.driver.connection.request

        def record_request(uri, *args, **kwargs):
            if kwargs.get("method") == "POST":
                sent["data"] = kwargs.get("data")

            return original_request(uri, *args, **kwargs)

        self.driver.connection.request = record_request
        status = self.driver.delete_record(record=record)
        self.assertTrue(status)

        data = sent["data"]

        if not isinstance(data, str):
            data = data.decode("utf-8")

        self.assertIn("<Name>%s</Name>" % zone.domain, data)

    def _get_posted_changes(self, operation, **params):
        # Run the operation and return the (action, values) of each change in
        # the changeset it posted.
        sent = {}
        original_request = self.driver.connection.request

        def record_request(uri, *args, **kwargs):
            if kwargs.get("method") == "POST":
                sent["data"] = kwargs.get("data")

            return original_request(uri, *args, **kwargs)

        self.driver.connection.request = record_request
        operation(**params)

        data = sent["data"]

        if not isinstance(data, str):
            data = data.decode("utf-8")

        return [
            (
                re.search(r"<Action>(.*?)</Action>", change).group(1),
                re.findall(r"<Value>(.*?)</Value>", change),
            )
            for change in re.findall(r"<Change>(.*?)</Change>", data, re.S)
        ]

    def test_update_multi_value_mx_record_keeps_priorities(self):
        zone = self.driver.list_zones()[0]
        record = [r for r in self.driver.list_records(zone=zone) if r.type == RecordType.MX][0]

        changes = self._get_posted_changes(
            self.driver.update_record,
            record=record,
            name=record.name,
            type=record.type,
            data="MX.EXAMPLE.COM.",
        )

        other_values = [
            "5 ALT1.ASPMX.L.GOOGLE.COM.",
            "5 ALT2.ASPMX.L.GOOGLE.COM.",
            "10 ASPMX2.GOOGLEMAIL.COM.",
            "10 ASPMX3.GOOGLEMAIL.COM.",
        ]
        self.assertEqual(
            changes,
            [
                ("DELETE", ["1 ASPMX.L.GOOGLE.COM."] + other_values),
                ("CREATE", ["1 MX.EXAMPLE.COM."] + other_values),
            ],
        )

    def test_delete_multi_value_srv_record_keeps_weight_and_port(self):
        zone = self.driver.list_zones()[0]
        record = [r for r in self.driver.list_records(zone=zone) if r.type == RecordType.SRV][0]

        changes = self._get_posted_changes(self.driver.delete_record, record=record)

        self.assertEqual(
            changes,
            [
                (
                    "DELETE",
                    ["1 10 5269 xmpp-server.example.com.", "2 12 5060 sip-server.example.com."],
                ),
                ("CREATE", ["2 12 5060 sip-server.example.com."]),
            ],
        )

    def test_update_single_value_srv_record_keeps_weight_and_port(self):
        zone = self.driver.list_zones()[0]
        record = Record(
            id="SRV:_sip._tcp",
            name="_sip._tcp",
            type=RecordType.SRV,
            data="sip.example.com.",
            zone=zone,
            driver=self.driver,
            extra={"ttl": 300, "priority": 1, "weight": 10, "port": 5060, "_multi_value": False},
        )

        changes = self._get_posted_changes(
            self.driver.update_record,
            record=record,
            name=record.name,
            type=record.type,
            data="sip2.example.com.",
            extra={"ttl": 300, "priority": 1, "weight": 10, "port": 5061},
        )

        self.assertEqual(
            changes,
            [
                ("DELETE", ["1 10 5060 sip.example.com."]),
                ("CREATE", ["1 10 5061 sip2.example.com."]),
            ],
        )

    def test_record_changes_propagate_list_records_failure(self):
        # A failed lookup must propagate instead of submitting an incomplete
        # update or delete changeset.
        zone = self.driver.list_zones()[0]
        record = Record(
            id="A:foo",
            name="foo",
            type=RecordType.A,
            data="1.2.3.4",
            zone=zone,
            driver=self.driver,
            extra={},
        )

        original_list_records = self.driver.list_records

        def boom(*args, **kwargs):
            raise RuntimeError("boom")

        self.driver.list_records = boom

        try:
            for operation in (self.driver.delete_record, self.driver.update_record):
                with self.subTest(operation=operation.__name__):
                    with self.assertRaisesRegex(RuntimeError, "boom"):
                        operation(record)
        finally:
            self.driver.list_records = original_list_records

    def test_with_record_set_metadata_no_matching_record(self):
        # If no record in the re-fetched set matches, the record is used
        # as-is.
        zone = self.driver.list_zones()[0]
        record = Record(
            id="A:no-such-record",
            name="no-such-record",
            type=RecordType.A,
            data="9.9.9.9",
            zone=zone,
            driver=self.driver,
            extra={},
        )

        result = self.driver._with_record_set_metadata(record)

        self.assertIs(result, record)
        self.assertNotIn("_multi_value", result.extra)

    def test_to_record_value(self):
        self.assertEqual(self.driver._to_record_value("1.2.3.4", None), "1.2.3.4")
        self.assertEqual(self.driver._to_record_value("1.2.3.4", {}), "1.2.3.4")
        self.assertEqual(
            self.driver._to_record_value("ASPMX.L.GOOGLE.COM.", {"priority": 1}),
            "1 ASPMX.L.GOOGLE.COM.",
        )
        self.assertEqual(
            self.driver._to_record_value(
                "sip.example.com.", {"priority": 1, "weight": 10, "port": 5060}
            ),
            "1 10 5060 sip.example.com.",
        )

    def test_delete_record_does_not_exist(self):
        zone = self.driver.list_zones()[0]
        record = self.driver.list_records(zone=zone)[0]
        Route53MockHttp.type = "RECORD_DOES_NOT_EXIST"
        try:
            self.driver.delete_record(record=record)
        except RecordDoesNotExistError as e:
            self.assertEqual(e.record_id, record.id)
        else:
            self.fail("Exception was not thrown")


class Route53MockHttp(MockHttp):
    fixtures = DNSFileFixtures("route53")
    keep_history = True

    def _2012_02_29_hostedzone_47234(self, method, url, body, headers):
        body = self.fixtures.load("get_zone.xml")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _2012_02_29_hostedzone(self, method, url, body, headers):
        # print method, url, body, headers
        if method == "POST":
            body = self.fixtures.load("create_zone.xml")
            return (httplib.CREATED, body, {}, httplib.responses[httplib.OK])
        body = self.fixtures.load("list_zones.xml")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _2012_02_29_hostedzone_47234_rrset(self, method, url, body, headers):
        body = self.fixtures.load("list_records.xml")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _2012_02_29_hostedzone_47234_rrset_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.xml")
        return (httplib.NOT_FOUND, body, {}, httplib.responses[httplib.NOT_FOUND])

    def _2012_02_29_hostedzone_4444_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.xml")
        return (httplib.NOT_FOUND, body, {}, httplib.responses[httplib.NOT_FOUND])

    def _2012_02_29_hostedzone_47234_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("zone_does_not_exist.xml")
        return (httplib.NOT_FOUND, body, {}, httplib.responses[httplib.NOT_FOUND])

    def _2012_02_29_hostedzone_47234_rrset_RECORD_DOES_NOT_EXIST(self, method, url, body, headers):
        if method == "POST":
            body = self.fixtures.load("invalid_change_batch.xml")
            return (
                httplib.BAD_REQUEST,
                body,
                {},
                httplib.responses[httplib.BAD_REQUEST],
            )
        body = self.fixtures.load("record_does_not_exist.xml")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _2012_02_29_hostedzone_47234_RECORD_DOES_NOT_EXIST(self, method, url, body, headers):
        body = self.fixtures.load("get_zone.xml")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])


if __name__ == "__main__":
    sys.exit(unittest.main())

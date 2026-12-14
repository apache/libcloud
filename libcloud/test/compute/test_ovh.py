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
from unittest.mock import patch

from libcloud.http import LibcloudConnection
from libcloud.test import no_internet
from libcloud.utils.py3 import httplib
from libcloud.compute.base import NodeAuthSSHKey
from libcloud.test.secrets import OVH_PARAMS
from libcloud.common.exceptions import BaseHTTPError
from libcloud.test.file_fixtures import ComputeFileFixtures
from libcloud.compute.drivers.ovh import OvhNodeDriver
from libcloud.test.common.test_ovh import BaseOvhMockHttp


class OvhMockHttp(BaseOvhMockHttp):
    """Fixtures needed for tests related to rating model"""

    fixtures = ComputeFileFixtures("ovh")

    def _json_1_0_auth_time_get(self, method, url, body, headers):
        body = self.fixtures.load("auth_time_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_region_get(self, method, url, body, headers):
        body = self.fixtures.load("region_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_flavor_get(self, method, url, body, headers):
        body = self.fixtures.load("flavor_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_flavor_region_SBG1_get(self, method, url, body, headers):
        body = self.fixtures.load("flavor_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_flavor_foo_id_get(self, method, url, body, headers):
        body = self.fixtures.load("flavor_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_image_get(self, method, url, body, headers):
        body = self.fixtures.load("image_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_snapshot_get(self, method, url, body, headers):
        return (httplib.OK, "[]", {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_image_foo_id_get(self, method, url, body, headers):
        body = self.fixtures.load("image_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_sshkey_region_SBG1_get(self, method, url, body, headers):
        body = self.fixtures.load("ssh_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_sshkey_post(self, method, url, body, headers):
        body = self.fixtures.load("ssh_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_ssh_mykey_get(self, method, url, body, headers):
        body = self.fixtures.load("ssh_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_instance_get(self, method, url, body, headers):
        body = self.fixtures.load("instance_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_instance_foo_get(self, method, url, body, headers):
        body = self.fixtures.load("instance_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_instance_foo_delete(self, method, url, body, headers):
        return (httplib.OK, "", {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_instance_post(self, method, url, body, headers):
        body = self.fixtures.load("instance_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_get(self, method, url, body, headers):
        body = self.fixtures.load("volume_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_post(self, method, url, body, headers):
        body = self.fixtures.load("volume_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_foo_get(self, method, url, body, headers):
        body = self.fixtures.load("volume_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_foo_delete(self, method, url, body, headers):
        return (httplib.OK, "", {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_foo_attach_post(self, method, url, body, headers):
        body = self.fixtures.load("volume_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_foo_detach_post(self, method, url, body, headers):
        body = self.fixtures.load("volume_get_detail.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_snapshot_region_SBG_1_get(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("volume_snapshot_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_snapshot_get(self, method, url, body, headers):
        body = self.fixtures.load("volume_snapshot_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_snapshot_foo_get(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("volume_snapshot_get_details.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_snapshot_foo_snap_delete(
        self, method, url, body, headers
    ):
        return (httplib.OK, None, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_volume_foo_snapshot__post(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("volume_snapshot_get_details.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_subsidiaryPrice_ovhSubsidiary_US_flavorId_foo_id_get(
        self, method, url, body, headers
    ):
        return self._json_1_0_cloud_subsidiaryPrice_flavorId_foo_id_ovhSubsidiary_US_get(
            method, url, body, headers
        )

    def _json_1_0_cloud_subsidiaryPrice_flavorId_foo_id_ovhSubsidiary_US_get(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("pricing_get.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _json_1_0_cloud_project_project_id_instance_get_invalid_app_key_error(
        self, method, url, body, headers
    ):
        body = '{"message":"Invalid application key"}'
        return (httplib.UNAUTHORIZED, body, {}, httplib.responses[httplib.OK])


@patch("libcloud.common.ovh.OvhConnection._timedelta", 42)
class OvhTests(unittest.TestCase):
    def setUp(self):
        OvhNodeDriver.connectionCls.conn_class = OvhMockHttp
        OvhMockHttp.type = None
        self.driver = OvhNodeDriver(*OVH_PARAMS)

    def test_region_argument(self):
        driver = OvhNodeDriver(*OVH_PARAMS)
        self.assertEqual(driver.connection.host, "api.ovh.com")

        driver = OvhNodeDriver(*OVH_PARAMS, region=None)
        self.assertEqual(driver.connection.host, "api.ovh.com")

        driver = OvhNodeDriver(*OVH_PARAMS, region="ca")

        driver = OvhNodeDriver(*OVH_PARAMS, region="eu")
        self.assertEqual(driver.connection.host, "eu.api.ovh.com")

        driver = OvhNodeDriver(*OVH_PARAMS, region="ca")
        self.assertEqual(driver.connection.host, "ca.api.ovh.com")

    @unittest.skipIf(no_internet(), "Internet is not reachable")
    def test_list_nodes_invalid_region(self):
        OvhNodeDriver.connectionCls.conn_class = LibcloudConnection
        driver = OvhNodeDriver(*OVH_PARAMS, region="invalid")

        expected_msg = r"invalid region argument was passed.*Used host: invalid.api.ovh.com.*"
        self.assertRaisesRegex(ValueError, expected_msg, driver.list_nodes)

        expected_msg = r"invalid region argument was passed.*Used host: invalid.api.ovh.com.*"
        self.assertRaisesRegex(
            ValueError, expected_msg, driver.connection.request_consumer_key, "1"
        )

    def test_invalid_application_key_correct_error(self):
        OvhMockHttp.type = "invalid_app_key_error"
        driver = OvhNodeDriver("appkeyinvalid", "application_secret", "project_id", "consumer_key")

        expected_msg = r"Invalid application key"
        self.assertRaisesRegex(BaseHTTPError, expected_msg, driver.list_nodes)

    def test_list_locations(self):
        locations = self.driver.list_locations()
        self.assertTrue(len(locations) > 0)

    def test_to_location_uses_region_code_as_id_and_name(self):
        location = self.driver._to_location("eu-west-par")
        self.assertEqual(location.id, "eu-west-par")
        self.assertEqual(location.name, "eu-west-par")
        self.assertEqual(location.country, "")

    def test_list_images(self):
        images = self.driver.list_images()
        self.assertTrue(len(images) > 0)

    def test_get_image(self):
        image = self.driver.get_image("foo-id")
        self.assertEqual(image.id, "foo-id")

    def test_list_sizes(self):
        sizes = self.driver.list_sizes()
        self.assertTrue(len(sizes) > 0)

    def test_get_size(self):
        size = self.driver.ex_get_size("foo-id")
        self.assertEqual(size.id, "foo-id")

    def test_list_key_pairs(self):
        keys = self.driver.list_sizes()
        self.assertTrue(len(keys) > 0)

    def test_get_key_pair(self):
        location = self.driver.list_locations()[0]
        key = self.driver.get_key_pair("mykey", location)
        self.assertEqual(key.name, "mykey")

    def test_import_key_pair_from_string(self):
        location = self.driver.list_locations()[0]
        key = self.driver.import_key_pair_from_string("mykey", "material", location)
        self.assertEqual(key.name, "mykey")

    def test_list_nodes(self):
        nodes = self.driver.list_nodes()
        self.assertTrue(len(nodes) > 0)

    def test_get_node(self):
        node = self.driver.ex_get_node("foo")
        self.assertEqual(node.name, "test_vm")

    def test_create_node(self):
        location = self.driver.list_locations()[0]
        image = self.driver.list_sizes(location)[0]
        size = self.driver.list_sizes(location)[0]
        node = self.driver.create_node(name="test_vm", image=image, size=size, location=location)
        self.assertEqual(node.name, "test_vm")

    def test_create_node_with_auth_imports_keypair(self):
        location = self.driver.list_locations()[0]
        image = self.driver.list_sizes(location)[0]
        size = self.driver.list_sizes(location)[0]
        key_pair = self.driver.list_key_pairs(location)[0]
        auth = NodeAuthSSHKey("new public key")
        connection_request = self.driver.connection.request

        with patch(
            "libcloud.compute.drivers.ovh.get_pubkey_ssh2_fingerprint",
            return_value="fingerprint",
        ):
            with patch("libcloud.compute.drivers.ovh.get_pubkey_comment", return_value="test"):
                with patch.object(self.driver, "list_key_pairs", return_value=[]):
                    with patch.object(
                        self.driver, "import_key_pair_from_string", return_value=key_pair
                    ) as import_key_pair:
                        with patch.object(self.driver, "get_key_pair", return_value=key_pair):
                            with patch.object(
                                self.driver.connection,
                                "request",
                                wraps=connection_request,
                            ) as request:
                                self.driver.create_node(
                                    name="test_vm",
                                    image=image,
                                    size=size,
                                    location=location,
                                    auth=auth,
                                )

        import_key_pair.assert_called_once_with(
            "test-fingerprint", auth.pubkey, ex_location=location
        )
        self.assertEqual(request.call_args_list[-1].kwargs["data"]["sshKeyId"], "ham-id")

    def test_create_node_with_auth_existing_keypair(self):
        location = self.driver.list_locations()[0]
        image = self.driver.list_sizes(location)[0]
        size = self.driver.list_sizes(location)[0]
        key_pair = self.driver.list_key_pairs(location)[0]
        auth = NodeAuthSSHKey("same key with a different comment")
        connection_request = self.driver.connection.request

        with patch(
            "libcloud.compute.drivers.ovh.get_pubkey_ssh2_fingerprint",
            return_value="same-fingerprint",
        ):
            with patch.object(self.driver, "list_key_pairs", return_value=[key_pair]):
                with patch.object(self.driver, "import_key_pair_from_string") as import_key_pair:
                    with patch.object(self.driver, "get_key_pair", return_value=key_pair):
                        with patch.object(
                            self.driver.connection,
                            "request",
                            wraps=connection_request,
                        ) as request:
                            self.driver.create_node(
                                name="test_vm",
                                image=image,
                                size=size,
                                location=location,
                                auth=auth,
                            )

        import_key_pair.assert_not_called()
        self.assertEqual(request.call_args_list[-1].kwargs["data"]["sshKeyId"], "ham-id")

    def test_create_node_rejects_auth_with_keyname(self):
        location = self.driver.list_locations()[0]
        image = self.driver.list_sizes(location)[0]
        size = self.driver.list_sizes(location)[0]

        with self.assertRaisesRegex(AttributeError, "Cannot specify auth and ex_keyname"):
            self.driver.create_node(
                name="test_vm",
                image=image,
                size=size,
                location=location,
                auth=NodeAuthSSHKey("public key"),
                ex_keyname="mykey",
            )

    def test_ex_find_or_import_keypair_handles_duplicate_key(self):
        location = self.driver.list_locations()[0]
        key_pair = self.driver.list_key_pairs(location)[0]
        auth_pubkey = "public key"

        with patch(
            "libcloud.compute.drivers.ovh.get_pubkey_ssh2_fingerprint",
            return_value="same-fingerprint",
        ):
            with patch.object(self.driver, "list_key_pairs", side_effect=[[], [key_pair]]):
                with patch.object(
                    self.driver,
                    "import_key_pair_from_string",
                    side_effect=BaseHTTPError(409, "Key already exists"),
                ):
                    result = self.driver.ex_find_or_import_keypair_by_key_material(
                        location, auth_pubkey
                    )

        self.assertEqual(result, {"keyName": key_pair.name, "keyId": key_pair.extra["id"]})

    def test_ex_find_or_import_keypair_without_public_key_comment(self):
        location = self.driver.list_locations()[0]
        key_pair = self.driver.list_key_pairs(location)[0]
        pubkey = (
            "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQDOfbWSXOlqvYjZmRO84/lIoV4gvuX+"
            "P1lLg50MMg6jZjLZIlYY081XPRmuom0xY0+BO++J2KgLl7gxJ6xMsKK2VQ+TakdfAH20"
            "XfMcTohd/zVCeWsbqZQvEhVXBo4hPIktcfNz0u9Ez3EtInO+kb7raLcRhOVi9QmOkOrC"
            "WtQU9mS71AWJuqI9H0YAnTiI8Hs5bn2tpMIqmTXT3g2bwywC25x1Nx9Hy0/FP+KUL6Ag"
            "vDXv47l+TgSDfTBEkvq+IF1ITrnaOG+nRE02oZC6cwHYTifM/IOollkujxIQmi2Z+j66"
            "OHSrjnEQugr0FqGJF2ygKfIh/i2u3fVLM60qE2NN"
        )

        with patch(
            "libcloud.compute.drivers.ovh.get_pubkey_ssh2_fingerprint",
            return_value="fingerprint",
        ):
            with patch.object(self.driver, "list_key_pairs", return_value=[]):
                with patch.object(
                    self.driver, "import_key_pair_from_string", return_value=key_pair
                ) as import_key_pair:
                    result = self.driver.ex_find_or_import_keypair_by_key_material(location, pubkey)

        import_key_pair.assert_called_once_with("unnamed-fingerprint", pubkey, ex_location=location)
        self.assertEqual(result, {"keyName": key_pair.name, "keyId": key_pair.extra["id"]})

    def test_resizing_node(self):
        self.assertTrue(self.driver.NODE_STATE_MAP["RESIZE"])

    def test_destroy_node(self):
        node = self.driver.list_nodes()[0]
        self.driver.destroy_node(node)

    def test_list_volumes(self):
        volumes = self.driver.list_volumes()
        self.assertTrue(len(volumes) > 0)

    def test_get_volume(self):
        volume = self.driver.ex_get_volume("foo")
        self.assertEqual(volume.name, "testvol")

    def test_create_volume(self):
        location = self.driver.list_locations()[0]
        volume = self.driver.create_volume(size=10, name="testvol", location=location)
        self.assertEqual(volume.name, "testvol")

    def test_destroy_volume(self):
        volume = self.driver.list_volumes()[0]
        self.driver.destroy_volume(volume)

    def test_attach_volume(self):
        node = self.driver.list_nodes()[0]
        volume = self.driver.ex_get_volume("foo")
        response = self.driver.attach_volume(node=node, volume=volume)
        self.assertTrue(response)

    def test_detach_volume(self):
        node = self.driver.list_nodes()[0]
        volume = self.driver.ex_get_volume("foo")
        response = self.driver.detach_volume(ex_node=node, volume=volume)
        self.assertTrue(response)

    def test_ex_list_snapshots(self):
        self.driver.ex_list_snapshots()

    def test_ex_get_volume_snapshot(self):
        self.driver.ex_get_volume_snapshot("foo")

    def test_list_volume_snapshots(self):
        volume = self.driver.ex_get_volume("foo")
        self.driver.list_volume_snapshots(volume)

    def test_create_volume_snapshot(self):
        volume = self.driver.ex_get_volume("foo")
        self.driver.create_volume_snapshot(volume)

    def test_destroy_volume_snapshot(self):
        snapshot = self.driver.ex_get_volume_snapshot("foo")
        result = self.driver.destroy_volume_snapshot(snapshot)
        self.assertTrue(result)

    def test_get_pricing(self):
        self.driver.ex_get_pricing("foo-id")


if __name__ == "__main__":
    sys.exit(unittest.main())

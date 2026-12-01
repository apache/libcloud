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


import os
import sys
import time
import shutil
import platform
import tempfile
import unittest
import threading
import multiprocessing
from unittest import mock

from libcloud.utils.files import exhaust_iterator
from libcloud.common.types import LibcloudError
from libcloud.storage.base import CHUNK_SIZE, Object, Container
from libcloud.storage.types import (
    ContainerIsNotEmptyError,
    InvalidContainerNameError,
    ContainerDoesNotExistError,
    ContainerAlreadyExistsError,
)

try:
    import fasteners  # noqa

    from libcloud.storage.drivers.local import LockLocalStorage, LocalStorageDriver
except ImportError:
    print("fasteners library is not available, skipping local_storage tests...")
    LocalStorageDriver = None


class PickleableAcquireLockInSubprocess:
    def __call__(self, pid, success):
        # For first process acquire should succeed and for the second it should fail
        lock = LockLocalStorage("/tmp/c", timeout=0.5)

        if pid == 1:
            with lock:
                # We use longer sleep when running tests in parallel to avoid
                # failures related to slower process spawn
                time.sleep(2.5)

            success.value = 1
        elif pid == 2:
            expected_msg = "Failed to acquire IPC lock"
            try:
                lock.__enter__()
            except LibcloudError as e:
                assert expected_msg in str(e)
                success.value = 1
        else:
            raise ValueError("Invalid pid")


class PickleableAcquireLockAfterFork:
    def __call__(self, path, result):
        try:
            with LockLocalStorage(path, timeout=0.1):
                result.value = 1
        except LibcloudError as exc:
            result.value = 2 if "Failed to acquire IPC lock" in str(exc) else 3


class LocalTests(unittest.TestCase):
    driver_type = LocalStorageDriver

    @classmethod
    def create_driver(self):
        self.key = tempfile.mkdtemp()
        return self.driver_type(self.key, None)

    def setUp(self):
        self.driver = self.create_driver()

    def tearDown(self):
        shutil.rmtree(self.key)
        self.key = None

    def make_tmp_file(self, content=None):
        if not content:
            content = b"blah" * 1024
        _, tmppath = tempfile.mkstemp()
        with open(tmppath, "wb") as fp:
            fp.write(content)
        return tmppath

    def remove_tmp_file(self, tmppath):
        try:
            os.unlink(tmppath)
        except Exception as e:
            msg = str(e)
            if "being used by another process" in msg and platform.system().lower() == "windows":
                return
            raise e

    @unittest.skipIf(platform.system().lower() == "windows", "Unsupported on Windows")
    def test_lock_local_storage(self):
        # 1. Acquire succeeds
        lock = LockLocalStorage("/tmp/a")
        with lock:
            self.assertTrue(True)

        # 2. Acquire fails because lock is already acquired
        lock = LockLocalStorage("/tmp/b", timeout=0.5)
        with lock:
            expected_msg = "Failed to acquire thread lock"
            self.assertRaisesRegex(LibcloudError, expected_msg, lock.__enter__)

        success_1 = multiprocessing.Value("i", 0)
        success_2 = multiprocessing.Value("i", 0)

        p1 = multiprocessing.Process(
            target=PickleableAcquireLockInSubprocess(),
            args=(
                1,
                success_1,
            ),
        )
        p1.start()

        time.sleep(0.2)

        p2 = multiprocessing.Process(
            target=PickleableAcquireLockInSubprocess(),
            args=(
                2,
                success_2,
            ),
        )
        p2.start()

        p1.join()
        p2.join()

        self.assertEqual(bool(success_1.value), True, "Check didn't pass")
        self.assertEqual(bool(success_2.value), True, "Second check didn't pass")

    @unittest.skipIf(platform.system().lower() == "windows", "Unsupported on Windows")
    def test_lock_local_storage_serializes_separate_instances(self):
        path = os.path.join(self.key, "shared-object")
        first_lock = LockLocalStorage(path)
        second_lock = LockLocalStorage(path, timeout=0.1)
        result = []

        def acquire_second_lock():
            try:
                with second_lock:
                    result.append("acquired")
            except LibcloudError as exc:
                result.append(str(exc))

        with first_lock:
            with LockLocalStorage(os.path.join(self.key, "other-object")):
                pass
            worker = threading.Thread(target=acquire_second_lock)
            worker.start()
            worker.join(timeout=3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(len(result), 1)
            self.assertIn("Failed to acquire thread lock", result[0])

        with second_lock:
            self.assertTrue(second_lock.thread_lock.locked())

    @unittest.skipUnless("fork" in multiprocessing.get_all_start_methods(), "Requires fork")
    def test_lock_local_storage_after_fork(self):
        context = multiprocessing.get_context("fork")
        result = context.Value("i", 0)
        path = os.path.join(self.key, "forked-object")
        with LockLocalStorage(path):
            worker = context.Process(target=PickleableAcquireLockAfterFork(), args=(path, result))
            worker.start()
            worker.join(timeout=3)
            if worker.is_alive():
                worker.terminate()
                worker.join()
                self.fail("Forked child did not finish acquiring the lock")
            self.assertEqual(worker.exitcode, 0)
            self.assertEqual(result.value, 2)

    def test_lock_local_storage_keeps_thread_lock_until_ipc_release(self):
        lock = LockLocalStorage(os.path.join(self.key, "release-order"))

        def release_ipc_lock():
            self.assertTrue(lock.thread_lock.locked())

        with mock.patch.object(lock.ipc_lock, "release", side_effect=release_ipc_lock):
            with lock:
                pass
        lock.ipc_lock.release()
        self.assertFalse(lock.thread_lock.locked())

    def test_lock_local_storage_releases_thread_lock_on_ipc_failure(self):
        for error in (None, OSError("lock unavailable"), KeyboardInterrupt()):
            with self.subTest(error=error):
                lock = LockLocalStorage(os.path.join(self.key, "lock-retry"))
                first_result = False if error is None else error
                with mock.patch.object(lock.ipc_lock, "acquire", side_effect=[first_result, True]):
                    expected_error = LibcloudError if error is None else type(error)
                    with self.assertRaises(expected_error) as exc:
                        lock.__enter__()
                    if error is not None:
                        self.assertIs(exc.exception, error)
                    self.assertFalse(lock.thread_lock.locked())
                    with lock:
                        self.assertTrue(lock.thread_lock.locked())
                    self.assertFalse(lock.thread_lock.locked())

    def test_list_containers_empty(self):
        containers = self.driver.list_containers()
        self.assertEqual(len(containers), 0)

    def test_containers_success(self):
        self.driver.create_container("test1")
        self.driver.create_container("test2")
        containers = self.driver.list_containers()
        self.assertEqual(len(containers), 2)

        container = containers[1]

        self.assertTrue("creation_time" in container.extra)
        self.assertTrue("modify_time" in container.extra)
        self.assertTrue("access_time" in container.extra)

        objects = self.driver.list_container_objects(container=container)
        self.assertEqual(len(objects), 0)

        objects = container.list_objects()
        self.assertEqual(len(objects), 0)

        for container in containers:
            self.driver.delete_container(container)

    def test_objects_success(self):
        tmppath = self.make_tmp_file()

        container = self.driver.create_container("test3")
        obj1 = container.upload_object(tmppath, "object1")
        obj2 = container.upload_object(tmppath, "path/object2")
        obj3 = container.upload_object(tmppath, "path/to/object3")
        obj4 = container.upload_object(tmppath, "path/to/object4.ext")

        with open(tmppath, "rb") as tmpfile:
            obj5 = container.upload_object_via_stream(tmpfile, "object5")

        obj6 = container.upload_object(tmppath, "foo5")
        obj7 = container.upload_object(tmppath, "foo6")
        obj8 = container.upload_object(tmppath, "Afoo7")

        objects = self.driver.list_container_objects(container=container)
        self.assertEqual(len(objects), 8)

        # Prefix filtering
        prefix = os.path.join("path", "invalid")
        objects = self.driver.list_container_objects(container=container, prefix=prefix)
        self.assertEqual(len(objects), 0)

        prefix = os.path.join("path", "to")
        objects = self.driver.list_container_objects(container=container, prefix=prefix)
        self.assertEqual(len(objects), 2)
        self.assertEqual(objects[0].name, "path/to/object3")
        self.assertEqual(objects[1].name, "path/to/object4.ext")

        prefix = "foo"
        objects = self.driver.list_container_objects(container=container, prefix=prefix)
        self.assertEqual(len(objects), 2)
        self.assertEqual(objects[0].name, "foo5")
        self.assertEqual(objects[1].name, "foo6")

        prefix = "foo5"
        objects = self.driver.list_container_objects(container=container, prefix=prefix)
        self.assertEqual(len(objects), 1)
        self.assertEqual(objects[0].name, "foo5")

        prefix = "foo6"
        objects = self.driver.list_container_objects(container=container, prefix=prefix)
        self.assertEqual(len(objects), 1)
        self.assertEqual(objects[0].name, "foo6")

        for obj in objects:
            self.assertNotEqual(obj.hash, None)
            self.assertEqual(obj.size, 4096)
            self.assertEqual(obj.container.name, "test3")
            self.assertTrue("creation_time" in obj.extra)
            self.assertTrue("modify_time" in obj.extra)
            self.assertTrue("access_time" in obj.extra)

        obj1.delete()
        obj2.delete()

        objects = container.list_objects()
        self.assertEqual(len(objects), 6)

        container.delete_object(obj3)
        container.delete_object(obj4)
        container.delete_object(obj5)
        container.delete_object(obj6)
        container.delete_object(obj7)
        container.delete_object(obj8)

        objects = container.list_objects()
        self.assertEqual(len(objects), 0)

        container.delete()
        self.remove_tmp_file(tmppath)

    def test_upload_object_via_stream_without_locking_propagates_error(self):
        driver = LocalStorageDriver(self.key, ex_use_locking=False)
        container = driver.create_container("failed-stream")
        error = OSError("source stream failed")

        def failing_stream():
            yield b"partial data"
            raise error

        with self.assertRaises(OSError) as raised:
            driver.upload_object_via_stream(failing_stream(), container, "object")

        self.assertIs(raised.exception, error)

    def test_upload_object_without_locking_propagates_copy_error(self):
        driver = LocalStorageDriver(self.key, ex_use_locking=False)
        container = driver.create_container("failed-copy")
        driver.upload_object_via_stream(iter([b"original"]), container, "object")
        missing_source = os.path.join(self.key, "missing-source")

        with self.assertRaises(FileNotFoundError):
            driver.upload_object(missing_source, container, "object")

    def test_upload_object_via_stream_without_locking_success(self):
        driver = LocalStorageDriver(self.key, ex_use_locking=False)
        container = driver.create_container("successful-stream")
        obj = driver.upload_object_via_stream(iter([b"first", b"second"]), container, "object")

        self.assertEqual(obj.size, 11)
        self.assertEqual(b"".join(driver.download_object_as_stream(obj)), b"firstsecond")

    def test_get_container_doesnt_exist(self):
        try:
            self.driver.get_container(container_name="container1")
        except ContainerDoesNotExistError:
            pass
        else:
            self.fail("Exception was not thrown")

    def test_get_container_success(self):
        self.driver.create_container("test4")
        container = self.driver.get_container(container_name="test4")
        self.assertTrue(container.name, "test4")
        container.delete()

    def test_get_object_container_doesnt_exist(self):
        try:
            self.driver.get_object(container_name="test-inexistent", object_name="test")
        except ContainerDoesNotExistError:
            pass
        else:
            self.fail("Exception was not thrown")

    def test_get_object_success(self):
        tmppath = self.make_tmp_file()
        container = self.driver.create_container("test5")
        container.upload_object(tmppath, "test")

        obj = self.driver.get_object(container_name="test5", object_name="test")

        self.assertEqual(obj.name, "test")
        self.assertEqual(obj.container.name, "test5")
        self.assertEqual(obj.size, 4096)
        self.assertNotEqual(obj.hash, None)
        self.assertTrue("creation_time" in obj.extra)
        self.assertTrue("modify_time" in obj.extra)
        self.assertTrue("access_time" in obj.extra)

        obj.delete()
        container.delete()
        self.remove_tmp_file(tmppath)

    def test_create_container_invalid_name(self):
        try:
            self.driver.create_container(container_name="new/container")
        except InvalidContainerNameError:
            pass
        else:
            self.fail("Exception was not thrown")

    def test_create_container_already_exists(self):
        container = self.driver.create_container(container_name="new-container")
        try:
            self.driver.create_container(container_name="new-container")
        except ContainerAlreadyExistsError:
            pass
        else:
            self.fail("Exception was not thrown")

        # success
        self.driver.delete_container(container)

    def test_create_container_success(self):
        name = "new_container"
        container = self.driver.create_container(container_name=name)
        self.assertEqual(container.name, name)
        self.driver.delete_container(container)

    def test_delete_container_doesnt_exist(self):
        container = Container(name="new_container", extra=None, driver=self.driver)
        try:
            self.driver.delete_container(container=container)
        except ContainerDoesNotExistError:
            pass
        else:
            self.fail("Exception was not thrown")

    def test_delete_container_not_empty(self):
        tmppath = self.make_tmp_file()
        container = self.driver.create_container("test6")
        obj = container.upload_object(tmppath, "test")

        try:
            self.driver.delete_container(container=container)
        except ContainerIsNotEmptyError:
            pass
        else:
            self.fail("Exception was not thrown")

        # success
        obj.delete()
        self.remove_tmp_file(tmppath)
        self.assertTrue(self.driver.delete_container(container=container))

    def test_delete_container_not_found(self):
        container = Container(name="foo_bar_container", extra={}, driver=self.driver)
        try:
            self.driver.delete_container(container=container)
        except ContainerDoesNotExistError:
            pass
        else:
            self.fail("Container does not exist but an exception was not" + "thrown")

    def test_delete_container_success(self):
        container = self.driver.create_container("test7")
        self.assertTrue(self.driver.delete_container(container=container))

    def test_download_object_success(self):
        tmppath = self.make_tmp_file()
        container = self.driver.create_container("test6")
        obj = container.upload_object(tmppath, "test")

        destination_path = tmppath + ".temp"
        result = self.driver.download_object(
            obj=obj,
            destination_path=destination_path,
            overwrite_existing=False,
            delete_on_failure=True,
        )

        self.assertTrue(result)

        obj.delete()
        container.delete()
        self.remove_tmp_file(tmppath)
        os.unlink(destination_path)

    def test_download_object_and_overwrite(self):
        tmppath = self.make_tmp_file()
        container = self.driver.create_container("test6")
        obj = container.upload_object(tmppath, "test")

        destination_path = tmppath + ".temp"
        result = self.driver.download_object(
            obj=obj,
            destination_path=destination_path,
            overwrite_existing=False,
            delete_on_failure=True,
        )

        self.assertTrue(result)

        try:
            self.driver.download_object(
                obj=obj,
                destination_path=destination_path,
                overwrite_existing=False,
                delete_on_failure=True,
            )
        except LibcloudError:
            pass
        else:
            self.fail("Exception was not thrown")

        result = self.driver.download_object(
            obj=obj,
            destination_path=destination_path,
            overwrite_existing=True,
            delete_on_failure=True,
        )

        self.assertTrue(result)

        # success
        obj.delete()
        container.delete()
        self.remove_tmp_file(tmppath)
        os.unlink(destination_path)

    def test_download_object_to_source_preserves_object(self):
        content = b"preserve this object"
        container = self.driver.create_container("same-file")
        object_path = os.path.join(self.key, container.name, "object")

        for destination_path in (object_path, os.path.dirname(object_path) + os.sep):
            with self.subTest(destination_path=destination_path):
                obj = self.driver.upload_object_via_stream(iter([content]), container, "object")
                result = self.driver.download_object(obj, destination_path, overwrite_existing=True)
                self.assertFalse(result)
                with open(object_path, "rb") as source:
                    self.assertEqual(source.read(), content)
                self.assertEqual(
                    self.driver.get_object(container.name, "object").size, len(content)
                )

    def test_download_object_as_stream_success(self):
        tmppath = self.make_tmp_file()
        container = self.driver.create_container("test6")
        obj = container.upload_object(tmppath, "test")

        stream = self.driver.download_object_as_stream(obj=obj, chunk_size=1024)

        self.assertTrue(hasattr(stream, "__iter__"))

        data = b"".join(stream)
        self.assertTrue(len(data), 4096)

        obj.delete()
        container.delete()
        self.remove_tmp_file(tmppath)

    def test_download_object_range_success(self):
        content = b"0123456789123456789"
        tmppath = self.make_tmp_file(content=content)
        container = self.driver.create_container("test6")
        obj = container.upload_object(tmppath, "test")

        destination_path = tmppath + ".temp"

        # 1. Only start_bytes provided
        result = self.driver.download_object_range(
            obj=obj,
            destination_path=destination_path,
            start_bytes=4,
            overwrite_existing=True,
            delete_on_failure=True,
        )
        self.assertTrue(result)

        with open(destination_path, "rb") as fp:
            written_content = fp.read()

        self.assertEqual(written_content, b"456789123456789")
        self.assertEqual(written_content, content[4:])

        # 2. start_bytes and end_bytes is provided
        result = self.driver.download_object_range(
            obj=obj,
            destination_path=destination_path,
            start_bytes=4,
            end_bytes=6,
            overwrite_existing=True,
            delete_on_failure=True,
        )
        self.assertTrue(result)

        with open(destination_path, "rb") as fp:
            written_content = fp.read()

        self.assertEqual(written_content, b"45")
        self.assertEqual(written_content, content[4:6])

        result = self.driver.download_object_range(
            obj=obj,
            destination_path=destination_path,
            start_bytes=0,
            end_bytes=1,
            overwrite_existing=True,
            delete_on_failure=True,
        )
        self.assertTrue(result)

        with open(destination_path, "rb") as fp:
            written_content = fp.read()

        self.assertEqual(written_content, b"0")
        self.assertEqual(written_content, content[0:1])

        result = self.driver.download_object_range(
            obj=obj,
            destination_path=destination_path,
            start_bytes=0,
            end_bytes=2,
            overwrite_existing=True,
            delete_on_failure=True,
        )
        self.assertTrue(result)

        with open(destination_path, "rb") as fp:
            written_content = fp.read()

        self.assertEqual(written_content, b"01")
        self.assertEqual(written_content, content[0:2])

        result = self.driver.download_object_range(
            obj=obj,
            destination_path=destination_path,
            start_bytes=0,
            end_bytes=len(content),
            overwrite_existing=True,
            delete_on_failure=True,
        )
        self.assertTrue(result)

        with open(destination_path, "rb") as fp:
            written_content = fp.read()

        self.assertEqual(written_content, b"0123456789123456789")
        self.assertEqual(written_content, content[0 : len(content)])

        obj.delete()
        container.delete()
        self.remove_tmp_file(tmppath)
        os.unlink(destination_path)

    def test_download_object_range_deletes_file_on_failure(self):
        container = self.driver.create_container("range-failure")
        obj = self.driver.upload_object_via_stream(iter([b"payload"]), container, "object")

        destination_path = os.path.join(self.key, "download")

        error = OSError("stream failed")

        def failing_iterator(*args, **kwargs):
            yield b"partial data"
            raise error

        with mock.patch.object(
            self.driver, "download_object_range_as_stream", side_effect=failing_iterator
        ):
            with self.assertRaises(OSError) as raised:
                self.driver.download_object_range(
                    obj=obj,
                    destination_path=destination_path,
                    start_bytes=0,
                    delete_on_failure=True,
                )

        self.assertIs(raised.exception, error)
        self.assertFalse(os.path.exists(destination_path))

    def test_download_object_range_preserves_partial_file_when_delete_on_failure_is_false(self):
        container = self.driver.create_container("range-failure-preserve")
        obj = self.driver.upload_object_via_stream(iter([b"payload"]), container, "object")

        destination_path = os.path.join(self.key, "download")

        error = OSError("stream failed")

        def failing_iterator(*args, **kwargs):
            yield b"partial data"
            raise error

        with mock.patch.object(
            self.driver, "download_object_range_as_stream", side_effect=failing_iterator
        ):
            with self.assertRaises(OSError) as raised:
                self.driver.download_object_range(
                    obj=obj,
                    destination_path=destination_path,
                    start_bytes=0,
                    delete_on_failure=False,
                )

        self.assertIs(raised.exception, error)
        self.assertTrue(os.path.exists(destination_path))

        with open(destination_path, "rb") as fp:
            self.assertEqual(fp.read(), b"partial data")

        os.unlink(destination_path)

    def test_download_object_range_as_stream_success(self):
        content = b"0123456789123456789"
        tmppath = self.make_tmp_file(content=content)
        container = self.driver.create_container("test6")
        obj = container.upload_object(tmppath, "test")

        # 1. Only start_bytes provided
        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=4, chunk_size=1024
        )
        written_content = b"".join(stream)

        self.assertEqual(written_content, b"456789123456789")
        self.assertEqual(written_content, content[4:])

        # 2. start_bytes and end_bytes is provided
        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=4, end_bytes=7, chunk_size=1024
        )
        written_content = b"".join(stream)

        self.assertEqual(written_content, b"456")
        self.assertEqual(written_content, content[4:7])

        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=0, end_bytes=1, chunk_size=1024
        )
        written_content = b"".join(stream)

        self.assertEqual(written_content, b"0")
        self.assertEqual(written_content, content[0:1])

        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=1, end_bytes=3, chunk_size=1024
        )
        written_content = b"".join(stream)

        self.assertEqual(written_content, b"12")
        self.assertEqual(written_content, content[1:3])

        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=0, end_bytes=len(content), chunk_size=1024
        )
        written_content = b"".join(stream)

        self.assertEqual(written_content, b"0123456789123456789")
        self.assertEqual(written_content, content[0 : len(content)])

        obj.delete()
        container.delete()
        self.remove_tmp_file(tmppath)

    def test_download_object_range_invalid_values(self):
        obj = Object("a", 500, "", {}, {}, None, None)
        tmppath = self.make_tmp_file(content="")

        expected_msg = "start_bytes must be greater than 0"
        self.assertRaisesRegex(
            ValueError,
            expected_msg,
            self.driver.download_object_range,
            obj=obj,
            destination_path=tmppath,
            start_bytes=-1,
        )

        expected_msg = "start_bytes must be smaller than end_bytes"
        self.assertRaisesRegex(
            ValueError,
            expected_msg,
            self.driver.download_object_range,
            obj=obj,
            destination_path=tmppath,
            start_bytes=5,
            end_bytes=4,
        )

        expected_msg = "start_bytes and end_bytes can't be the same"
        self.assertRaisesRegex(
            ValueError,
            expected_msg,
            self.driver.download_object_range,
            obj=obj,
            destination_path=tmppath,
            start_bytes=5,
            end_bytes=5,
        )

    def test_download_object_range_as_stream_respects_chunk_size(self):
        content = bytes(range(256)) * 100
        container = self.driver.create_container("range-chunks")
        path = os.path.join(self.key, container.name, "object")
        with open(path, "wb") as fp:
            fp.write(content)
        obj = container.get_object("object")

        for chunk_size in (3, None, 0):
            for end_bytes in (20005, None):
                with self.subTest(chunk_size=chunk_size, end_bytes=end_bytes):
                    chunks = list(
                        self.driver.download_object_range_as_stream(
                            obj, start_bytes=5, end_bytes=end_bytes, chunk_size=chunk_size
                        )
                    )
                    self.assertEqual(b"".join(chunks), content[5:end_bytes])
                    self.assertTrue(
                        all(0 < len(chunk) <= (chunk_size or CHUNK_SIZE) for chunk in chunks)
                    )

    def test_download_object_range_as_stream_reads_only_requested_bytes(self):
        content = b"0123456789" * 100
        container = self.driver.create_container("range-reads")
        path = os.path.join(self.key, container.name, "object")
        with open(path, "wb") as fp:
            fp.write(content)
        obj = container.get_object("object")

        with open(path, "rb") as fp:
            with mock.patch.object(fp, "read", wraps=fp.read) as read:
                with mock.patch(
                    "libcloud.storage.drivers.local.open", return_value=fp, create=True
                ):
                    chunks = list(
                        self.driver.download_object_range_as_stream(
                            obj, start_bytes=5, end_bytes=12, chunk_size=3
                        )
                    )

        self.assertEqual(b"".join(chunks), content[5:12])
        self.assertEqual(read.call_args_list, [mock.call(3), mock.call(3), mock.call(1)])

    def test_download_object_range_writes_chunks_before_reading_next(self):
        container = self.driver.create_container("range-writes")
        path = os.path.join(self.key, container.name, "object")
        with open(path, "wb") as fp:
            fp.write(b"0123456789")
        obj = container.get_object("object")
        destination = os.path.join(self.key, "download")

        with open(destination, "wb") as fp:
            with mock.patch.object(fp, "write", wraps=fp.write) as write:

                def chunks():
                    yield b"123"
                    write.assert_called_once_with(b"123")
                    yield b"45"

                with mock.patch.object(
                    self.driver, "download_object_range_as_stream", return_value=chunks()
                ):
                    with mock.patch(
                        "libcloud.storage.drivers.local.open", return_value=fp, create=True
                    ):
                        self.assertTrue(
                            self.driver.download_object_range(
                                obj,
                                destination,
                                start_bytes=1,
                                end_bytes=6,
                                overwrite_existing=True,
                            )
                        )

        with open(destination, "rb") as fp:
            self.assertEqual(fp.read(), b"12345")

    def test_download_object_range_as_stream_rejects_negative_chunk_size(self):
        container = self.driver.create_container("range-negative-chunk")
        path = os.path.join(self.key, container.name, "object")
        with open(path, "wb") as fp:
            fp.write(b"0123456789")
        obj = container.get_object("object")

        stream = self.driver.download_object_range_as_stream(obj, start_bytes=1, chunk_size=-1)
        self.assertRaisesRegex(ValueError, "chunk_size must be greater than 0", next, stream)

    def test_download_object_range_as_stream_stops_at_early_eof(self):
        container = self.driver.create_container("range-early-eof")
        path = os.path.join(self.key, container.name, "object")
        with open(path, "wb") as fp:
            fp.write(b"0123456789")
        obj = container.get_object("object")

        with open(path, "rb") as fp:
            with mock.patch.object(fp, "read", side_effect=[b"56", b""]) as read:
                with mock.patch(
                    "libcloud.storage.drivers.local.open", return_value=fp, create=True
                ):
                    chunks = list(
                        self.driver.download_object_range_as_stream(
                            obj, start_bytes=5, end_bytes=9, chunk_size=3
                        )
                    )

        self.assertEqual(chunks, [b"56"])
        self.assertEqual(read.call_args_list, [mock.call(3), mock.call(2)])

    def test_download_object_range_as_stream_invalid_values(self):
        content = b"0123456789123456789"
        tmppath = self.make_tmp_file(content=content)
        container = self.driver.create_container("test6")
        obj = container.upload_object(tmppath, "test")

        expected_msg = "start_bytes must be greater than 0"
        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=-1, end_bytes=None, chunk_size=1024
        )
        self.assertRaisesRegex(ValueError, expected_msg, exhaust_iterator, stream)

        expected_msg = "start_bytes must be smaller than end_bytes"
        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=5, end_bytes=4, chunk_size=1024
        )
        self.assertRaisesRegex(ValueError, expected_msg, exhaust_iterator, stream)

        expected_msg = "end_bytes is larger than file size"
        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=5, end_bytes=len(content) + 1, chunk_size=1024
        )

        expected_msg = "start_bytes and end_bytes can't be the same"
        stream = self.driver.download_object_range_as_stream(
            obj=obj, start_bytes=5, end_bytes=5, chunk_size=1024
        )

        obj.delete()
        container.delete()
        self.remove_tmp_file(tmppath)


if not LocalStorageDriver:

    class LocalTests(unittest.TestCase):  # NOQA
        pass


if __name__ == "__main__":
    sys.exit(unittest.main())

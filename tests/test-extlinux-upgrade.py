#!/usr/bin/env python3
import gzip
from pathlib import Path
import subprocess
import tempfile
import unittest

HELPER = Path(__file__).resolve().parents[1] / "device-tree/boot/debian-tegra-extlinux"
OLD = "6.12.118-tegra-tx1"
NEW = "6.12.121-tegra-tx1"
VERSION = "6.12.121-1+tegra15"
DTB = "tegra210-p2371-2180-nvgpu-fan-ov5693.dtb"


class BootUpgrade(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        self.boot = self.root / "boot"
        legacy = self.root / "usr/local/sbin/debian-tegra-refresh-sd-boot"
        legacy.parent.mkdir(parents=True)
        legacy.touch()
        self.conf = self.boot / "extlinux/extlinux.conf"
        self.conf.parent.mkdir(parents=True)
        self.original = (
            "TIMEOUT 30\nDEFAULT camera\nMENU TITLE Debian\n\n"
            f"LABEL camera\n    MENU LABEL {OLD}\n    LINUX /boot/Image-{OLD}\n"
            f"    INITRD /boot/initrd.img-{OLD}\n    FDT /boot/{DTB}\n"
            "    APPEND ${cbootargs} root=PARTUUID=abc rw\n"
        )
        self.conf.write_text(self.original)
        (self.boot / DTB).write_bytes(b"original DTB")
        self.dtb = self.root / f"usr/lib/linux-image-{NEW}/nvidia" / DTB
        self.dtb.parent.mkdir(parents=True)
        self.dtb.write_bytes(b"\xd0\x0d\xfe\xednew DTB")
        self.kernel = bytes(56) + b"ARMd" + b"kernel"
        (self.boot / f"vmlinuz-{NEW}").write_bytes(gzip.compress(self.kernel))
        self.initrd = self.boot / f"initrd.img-{NEW}"
        self.initrd.write_bytes(b"fixture initrd")

    def call(self, *extra, abi=NEW):
        return subprocess.run(["python3", str(HELPER), "--root", str(self.root),
                               abi, VERSION, *extra], capture_output=True, text=True)

    def run_ok(self, *extra, **kwargs):
        result = self.call(*extra, **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_upgrade_and_reinstall_are_safe(self):
        self.run_ok("--board", "tx1")
        config = self.conf.read_text()
        self.assertIn(f"DEFAULT camera-kernel-{NEW}\n", config)
        self.assertIn(self.original[self.original.index("LABEL camera"):], config)
        self.assertEqual(config.count("APPEND ${cbootargs} root=PARTUUID=abc rw"), 2)
        self.assertIn(f"    FDT /boot/tegra-dtbs/{NEW}/{DTB}", config)
        self.assertEqual((self.boot / DTB).read_bytes(), b"original DTB")
        self.assertEqual((self.boot / f"Image-{NEW}").read_bytes(), self.kernel)
        self.assertEqual((self.boot / f"tegra-dtbs/{NEW}/{DTB}").read_bytes(), self.dtb.read_bytes())
        self.run_ok("--board", "tx1")
        self.assertEqual(self.conf.read_text(), config)
        self.run_ok("--board", "tx1", abi=OLD)
        self.assertEqual(self.conf.read_text(), config)

    def test_nano_board_dtb_and_flags_are_preserved(self):
        nano = "tegra210-p3450-0000-nvgpu-emc.dtb"
        (self.dtb.parent / nano).write_bytes(self.dtb.read_bytes())
        self.conf.write_text(self.original.replace(DTB, nano).replace(" rw", " rw debian_tegra.nano_emc=1"))
        self.run_ok("--board", "nano")
        config = self.conf.read_text()
        self.assertIn(f"FDT /boot/tegra-dtbs/{NEW}/{nano}", config)
        self.assertEqual(config.count("debian_tegra.nano_emc=1"), 2)

    def test_missing_assets_or_invalid_header_leave_default(self):
        self.initrd.unlink()
        self.assertNotEqual(self.call("--board", "tx1").returncode, 0)
        self.assertEqual(self.conf.read_text(), self.original)
        self.initrd.write_bytes(b"fixture initrd")
        (self.boot / f"vmlinuz-{NEW}").write_bytes(gzip.compress(b"not a kernel"))
        self.assertNotEqual(self.call("--board", "tx1").returncode, 0)
        self.assertEqual(self.conf.read_text(), self.original)

    def test_wrong_board_and_unmanaged_are_untouched(self):
        self.run_ok("--board", "nano")
        self.assertEqual(self.conf.read_text(), self.original)
        (self.root / "usr/local/sbin/debian-tegra-refresh-sd-boot").unlink()
        self.run_ok("--board", "tx1")
        self.assertEqual(self.conf.read_text(), self.original)

    def test_custom_default_is_untouched(self):
        custom = self.original.replace(f"/boot/Image-{OLD}", "/boot/custom-image")
        self.conf.write_text(custom)
        self.run_ok("--board", "tx1")
        self.assertEqual(self.conf.read_text(), custom)


if __name__ == "__main__":
    unittest.main()

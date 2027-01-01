import os
import tempfile
from pathlib import Path
import unittest
from wattwatch.sensors import Sensors, nvidia_rows, windows_inventory, DemoSensors


class SensorTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Linux sysfs names contain colons, invalid on Windows")
    def test_rapl_top_level_only_and_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            sys=Path(temp);power=sys/"class/powercap";power.mkdir(parents=True)
            for key,name,j in (("intel-rapl:0","package-0","150000000"),("intel-rapl:0:0","core","9000"),("intel-rapl:1","package-1","broken")):
                path=power/key;path.mkdir()
                (path/"name").write_text(name)
                (path/"energy_uj").write_text(j)
                (path/"max_energy_range_uj").write_text("100000000000")
            rows=Sensors(sysroot=sys,system="Linux").rapl(12)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0].counter_j,150)
            self.assertIsNone(rows[1].counter_j)

    def test_amd_power_and_duplicate(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);hw=root/"class/drm/card0/device/hwmon/hwmon3";hw.mkdir(parents=True)
            (hw/"name").write_text("amdgpu")
            (hw/"power1_average").write_text("90000000")
            rows=Sensors(sysroot=root).amd(2,set())
            self.assertEqual(rows[0].watts,90)
            self.assertFalse(Sensors(sysroot=root).amd(2,{"device"}))

    def test_nvidia_quoted_name_and_invalid_power(self):
        rows=nvidia_rows('00000000:01:00.0,"GPU, name",103.25\n0000:02:00.0,other,N/A\ninvalid\n',5)
        self.assertEqual(rows[0].label,"GPU, name")
        self.assertEqual(rows[0].key,"nv:00000000:01:00.0")
        self.assertEqual(rows[0].watts,103.25)
        self.assertIsNone(rows[1].watts)
        self.assertIsNone(nvidia_rows("bus,name,nan",1)[0].watts)

    def test_windows_inventory_fixture(self):
        self.assertEqual(windows_inventory('{"CPU":["Core X"],"GPU":"Adapter Y","Storage":["Disk Z"],"Motherboard":["Board"]}'),
                         [("CPU","Core X"),("GPU","Adapter Y"),("Storage","Disk Z"),("Motherboard","Board")])
        self.assertFalse(windows_inventory("not json"))

    def test_demo_is_distinct(self):
        _, readings=DemoSensors().sample()
        self.assertTrue(all(r.kind=="simulation" for r in readings))

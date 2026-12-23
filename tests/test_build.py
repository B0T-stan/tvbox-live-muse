import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import build

class TestBuild(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(build.normalize_channel("CCTV-1 综合高清"), "CCTV1")
        self.assertEqual(build.normalize_channel("央视十三套"), "CCTV13")
        self.assertEqual(build.normalize_channel("CCTV5+体育赛事"), "CCTV5+")
        self.assertEqual(build.normalize_channel("湖南卫视HD"), "湖南卫视")

    def test_cctv_numeric_order(self):
        names = ["CCTV10", "CCTV2", "CCTV5+", "CCTV5", "CCTV1", "湖南卫视"]
        self.assertEqual(sorted(names, key=build.sort_key),
                         ["CCTV1", "CCTV2", "CCTV5", "CCTV5+", "CCTV10", "湖南卫视"])

    def test_classify(self):
        self.assertEqual(build.classify("CCTV1"), "央视频道")
        self.assertEqual(build.classify("湖南卫视"), "卫视频道")
        self.assertEqual(build.classify("东方卫视"), "卫视频道")
        self.assertEqual(build.classify("深圳卫视"), "卫视频道")
        self.assertEqual(build.classify("北京文艺"), "北京")
        self.assertEqual(build.classify("杭州综合"), "浙江")
        self.assertEqual(build.classify("长沙新闻"), "湖南")
        self.assertEqual(build.classify("凤凰卫视中文台"), "其他地区")
        self.assertEqual(build.classify("某某频道"), "其他频道")

    def test_parse_txt_multiline(self):
        s = build.parse_txt("央视,#genre#\nCCTV1,https://a.example/1.m3u8#https://b.example/1.m3u8$1080\n",
                            "t", 50)
        self.assertEqual(len(s), 2)
        self.assertTrue(all(x.name == "CCTV1" for x in s))

if __name__ == "__main__":
    unittest.main()

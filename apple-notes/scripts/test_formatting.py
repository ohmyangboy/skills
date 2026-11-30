import unittest

from formatting import FormatError, document, from_html, verify_native
from notes import NotesError, prepare


class NativeFormattingTests(unittest.TestCase):
    def test_background_default_does_not_require_native_formatting(self):
        for action in ("create", "update"):
            request = {"action": action, "title": "标题", "text": "正文"}
            background = prepare(request)
            native = prepare(dict(request, formatMode="native"))
            self.assertEqual(background["formatMode"], "background")
            self.assertEqual(background["formatVerification"], "not-checked")
            self.assertEqual(native["formatVerification"], "needs-native-formatting")
            self.assertEqual(background["html"], native["html"])
        with self.assertRaises(NotesError):
            prepare(dict(request, formatMode="invalid"))

    def test_full_emoji_title_only_once(self):
        value = document("create", "📅 行事历", [
            {"type": "title", "text": "📅 行事历"},
            {"type": "heading", "text": "本轮目标"},
            {"type": "body", "text": "常规正文 Apple Notes 123。"}])
        self.assertEqual(value["html"].count("📅 行事历"), 1)
        self.assertEqual(value["nativeFormatPlan"][0]["text"], "📅 行事历")
        self.assertEqual(value["formatVerification"], "needs-native-formatting")

    def test_native_export_fragments_keep_one_title(self):
        html = '<div><h1>📅</h1><h1> </h1><h1>行事历</h1><h1><br></h1></div>\n<div>正文。<br></div>'
        checked = verify_native(html, [{"type": "title", "text": "📅 行事历"}, {"type": "body", "text": "正文。"}])
        self.assertTrue(checked["verified"])

    def test_old_font_exports_cannot_be_reimported(self):
        for html in ('<div><span style="font-size:9px">正文</span></div>',
                     '<font face=".AppleSystemUIFontBold">正文</font>'):
            with self.subTest(html=html), self.assertRaises(FormatError):
                from_html(html)

    def test_all_bold_body_is_not_verified(self):
        checked = verify_native('<div><b>全部粗体</b></div>', [{"type": "body", "text": "全部粗体"}])
        self.assertFalse(checked["verified"])

    def test_requested_inline_emphasis_is_preserved(self):
        html = '<div><b>重点</b>，普通正文。</div>'
        value = document("update", None, from_html(html))
        self.assertTrue(verify_native(html, value["nativeFormatPlan"])["verified"])
        self.assertFalse(verify_native('<div><b>重点，普通正文。</b></div>', value["nativeFormatPlan"])["verified"])

    def test_native_list_and_quote_types(self):
        cases = [('dashed', '<ul class="Apple-dash-list"><li>项目</li></ul>'),
                 ('bullet', '<ul><li>项目</li></ul>'),
                 ('numbered', '<ol><li>项目</li></ol>'),
                 ('quote', '<blockquote><div>项目<br></div></blockquote>'),
                 ('monospaced', '<div><tt>项目</tt></div>')]
        for kind, html in cases:
            with self.subTest(kind=kind):
                self.assertTrue(verify_native(html, [{"type": kind, "text": "项目"}])["verified"])

    def test_text_and_links_survive_semantic_input(self):
        html = '<h2>本轮目标</h2><div>中英文 &amp; &lt;tag&gt; <a href="https://example.com">链接</a></div>'
        value = document("update", None, from_html(html))
        self.assertIn('href="https://example.com"', value["html"])
        self.assertEqual(value["nativeFormatPlan"][1]["text"], '中英文 & <tag> 链接')


if __name__ == "__main__":
    unittest.main()

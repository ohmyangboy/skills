import unittest
from markdown_bridge import export_markdown, render_markdown, structure
from formatting import FormatError
from notes import prepare

class MarkdownTests(unittest.TestCase):
    def test_nested_lists_links_code_roundtrip(self):
        source='<div>文章</div><div>正文 * 字符 &amp; 中文</div><ol start="3"><li>第一项<ul><li><a href="https://example.com?a=1&amp;b=2">资料</a></li></ul></li><li><code>x &lt; 2</code></li></ol>'
        md=export_markdown(source)
        result=prepare({'action':'update','markdown':md})
        self.assertEqual(structure(source),structure(result['html']))
        self.assertTrue(result['markdownRendered'])
        self.assertFalse(result['canPastePlaintext'])
        self.assertEqual(result['formatVerification'],'not-checked')
    def test_spacing_keeps_list_and_code_intact(self):
        source='# 标题\n\n## 小节\n\n段落一\n\n段落二\n\n1. 甲\n2. 乙\n\n```js\nconst x = 1;\nconst y = 2;\n```'
        html=render_markdown(source,'update')['html']
        self.assertEqual(html.count('<div><br></div>'),5)
        self.assertNotIn('<div><br></div>',html.split('<ol>')[1].split('</ol>')[0])
        self.assertNotIn('<div><br></div>',html.split('<pre')[1].split('</pre>')[0])
        self.assertIn('const x = 1;\nconst y = 2;',html)

    def test_create_title_once(self):
        v=render_markdown('## 小节\n\n- 项目','create','测试')
        self.assertEqual(v['html'].count('测试'),1)
        self.assertIn('<ul>',v['html'])
        self.assertIn('<li ',v['html'])
    def test_complex_input_refused(self):
        for value in ['# 标题\n\n![图](a.png)', '# 标题\n\n- [x] 完成','# 标题\n\n<table><tr><td>文本</td></tr></table>','# 标题\n\n| A | B |\n| --- | --- |\n| 1 | 2 |']:
            with self.subTest(value=value),self.assertRaises(FormatError):render_markdown(value,'update')
        with self.assertRaises(FormatError):export_markdown('<div>标题</div><img src="a">')
    def test_unsafe_link_refused(self):
        with self.assertRaises(FormatError):render_markdown('# 标题\n\n[链接](file:///tmp/a)','update')
    def test_multiple_titles_refused(self):
        with self.assertRaises(FormatError):render_markdown('# 标题\n\n# 第二个','update')

if __name__=='__main__':unittest.main()

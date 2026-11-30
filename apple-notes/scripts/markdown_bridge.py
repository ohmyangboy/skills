"""Markdown -> Notes HTML. Complex native objects never pass through this path."""
import re
from html.parser import HTMLParser
from formatting import FormatError


def render_markdown(value, action, title=None):
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        raise FormatError('Markdown 输入需要 markdown-it-py；请安装 scripts/requirements.txt 中的依赖。')
    if not isinstance(value, str) or not value.strip():
        raise FormatError('Markdown 正文不能为空。')
    if re.search(r'^\s*(?:[-+*]|\d+[.)])\s+\[[ xX]\]', value, re.M):
        raise FormatError('核对清单不能通过 Markdown 整篇覆盖。')
    if re.search(r'^\s*\|?.*\|.*\n\s*\|?\s*:?-{3,}', value, re.M):
        raise FormatError('表格需要单独保留，不能作为普通 Markdown 导入。')
    if re.search(r'\]\(\s*<?(?:file|javascript|data):', value, re.I):
        raise FormatError('不支持的链接地址。')
    md = MarkdownIt('commonmark', {'html': True})
    tokens = md.parse(value)
    def check(items):
        for t in items:
            if t.type in {'html_block', 'html_inline', 'image'}:
                raise FormatError('Markdown 不接受原始 HTML、图片或附件；请保留复杂原笔记。')
            if t.type == 'link_open' and not (t.attrGet('href') or '').startswith(('https://','http://','mailto:','applenotes:')):
                raise FormatError('不支持的链接地址。')
            check(t.children or [])
    check(tokens)
    if action == 'create':
        if not isinstance(title,str) or not title.strip() or '\n' in title:
            raise FormatError('创建需要完整的单行标题。')
        if tokens and tokens[0].type == 'heading_open' and tokens[0].tag == 'h1':
            if tokens[1].content != title:
                raise FormatError('Markdown 首标题必须与 title 一致。')
        else:
            # Escape punctuation so a literal title does not become inline markup.
            literal = re.sub(r'([\\`*_{}\[\]()#+.!<>~-])', r'\\\1', title)
            value = '# ' + literal + '\n\n' + value
            tokens = md.parse(value)
    if not tokens or tokens[0].type != 'heading_open' or tokens[0].tag != 'h1':
        raise FormatError('更新 Markdown 首段必须是 # 完整笔记标题。')
    if sum(t.type == 'heading_open' and t.tag == 'h1' for t in tokens) != 1:
        raise FormatError('只允许首段使用一级标题。')
    # Markdown blank lines delimit blocks; Notes drops the resulting CSS margins.
    # Insert one real empty paragraph between top-level blocks, never inside lists/code.
    from markdown_it.token import Token
    spaced = []
    seen_block = False
    for token in tokens:
        if token.level == 0 and token.nesting >= 0 and token.type != 'inline':
            if seen_block:
                gap = Token('html_block', '', 0)
                gap.content = '<div><br></div>\n'
                spaced.append(gap)
            seen_block = True
        spaced.append(token)
    html = md.renderer.render(spaced, md.options, {})
    # Measured Notes importer sizes, shared with formatting.py; not native-style proof.
    def style(m):
        tag, attrs = m.group(1), m.group(2) or ''
        size = 33 if tag == 'h1' else 26 if tag == 'h2' else 20
        weight = 700 if tag.startswith('h') else 400
        family = 'monospace' if tag in {'pre','code'} else '-apple-system'
        return f'<{tag}{attrs} style="font-family:{family};font-size:{size}px;font-weight:{weight}">'
    html = re.sub(r'<(h[1-6]|p|li|pre|code|blockquote)(\s[^>]*)?>', style, html)
    return {'html': html, 'nativeFormatPlan': [], 'formatVerification': 'not-checked'}


def structure(html):
    """Read-back invariants: links, list nesting/items and code text, ignoring fonts."""
    class Scan(HTMLParser):
        def __init__(self):
            super().__init__(); self.links=[]; self.lists=[]; self.stack=[]
        def handle_starttag(self,tag,attrs):
            attrs=dict(attrs)
            if tag=='a': self.links.append(attrs.get('href',''))
            if tag in {'ul','ol'}:
                self.stack.append(tag);self.lists.append(('open',tag,attrs.get('start','1') if tag=='ol' else ''))
            if tag=='li': self.lists.append(('item',tuple(self.stack)))
        def handle_endtag(self,tag):
            if tag in {'ul','ol'}:
                self.lists.append(('close',tag))
                if self.stack:self.stack.pop()
    p=Scan();p.feed(html)
    return {'links':p.links,'lists':p.lists}


def export_markdown(html):
    """Export conservative Notes HTML to editable Markdown; verify round trip."""
    try:
        from bs4 import BeautifulSoup, NavigableString
    except ImportError:
        raise FormatError('导出需要 beautifulsoup4；请安装 scripts/requirements.txt。')
    soup=BeautifulSoup(html, 'html.parser')
    allowed={'div','p','h1','h2','h3','h4','h5','h6','br','b','strong','i','em','u','s','a','tt','code','pre','blockquote','ul','ol','li','font','span','hr'}
    for tag in soup.find_all():
        if tag.name not in allowed or re.search('checklist|Apple-dash-list', str(tag.attrs), re.I):
            raise FormatError('导出包含不支持的复杂结构。')
        if tag.name=='u' and not tag.find('a') and not tag.find_parent('a'):
            raise FormatError('当前 Markdown 往返不支持独立下划线。')
        if tag.name=='s':
            raise FormatError('当前 Markdown 往返不支持删除线。')
    def esc(text):
        return re.sub(r'([\\`*_{}\[\]()#+.!<>~|\-])',r'\\\1',str(text))
    def walk(node, depth=0):
        if isinstance(node,NavigableString): return esc(node)
        tag=node.name
        if tag in {'ul','ol'}:
            rows=[]
            start=int(node.get('start',1))
            for i,li in enumerate(node.find_all('li',recursive=False)):
                prefix=f'{start+i}. ' if tag=='ol' else '- '
                body=''.join(walk(c,depth+1) for c in li.children).strip()
                lines=body.splitlines()
                rows.append(prefix+('\n'+' '*len(prefix)).join(lines))
            return '\n\n'+'\n'.join(rows)+'\n\n'
        content=''.join(walk(c,depth) for c in node.children)
        if tag in {'div','p','li'}: return content.strip()+'\n\n'
        if tag and re.fullmatch('h[1-6]',tag): return '#' * int(tag[1])+' '+content.strip()+'\n\n'
        if tag=='br': return '\n'
        if tag=='hr': return '\n\n---\n\n'
        if tag in {'b','strong'}: return '**'+content.strip()+'**' if content.strip() else content
        if tag in {'i','em'}: return '*'+content.strip()+'*' if content.strip() else content
        if tag=='a': return '['+content.strip()+'](<'+node.get('href','').replace('>','%3E')+'>)'
        if tag in {'tt','code'}:
            raw=node.get_text();fence='`'*(max([len(x) for x in re.findall(r'`+',raw)]+[0])+1)
            return fence+' '+raw+' '+fence
        if tag=='pre':
            raw=node.get_text(); fence='`'*max(3,max([len(x) for x in re.findall(r'`+',raw)]+[0])+1)
            return '\n\n'+fence+'\n'+raw+'\n'+fence+'\n\n'
        if tag=='blockquote':return '\n\n'+'\n'.join('> '+x for x in content.strip().splitlines())+'\n\n'
        return content
    value=''.join(walk(c) for c in soup.children).strip()
    # Notes often exports a plain first paragraph rather than a semantic h1.
    if not value.startswith('# '):
        first,_,rest=value.partition('\n')
        value='# '+first+'\n'+rest
    value=re.sub(r'\n{3,}','\n\n',value)+'\n'
    rendered=render_markdown(value,'update')['html']
    def words(h):return ''.join(BeautifulSoup(h,'html.parser').get_text().split())
    if words(html)!=words(rendered) or structure(html)!=structure(rendered):
        raise FormatError('Markdown 往返改变文字、链接或列表结构；停止导出用于覆盖。')
    return value


if __name__ == '__main__':
    import argparse,json
    from pathlib import Path
    ap=argparse.ArgumentParser(description='只读导出 get 快照为 Markdown，执行内容与列表往返核验。')
    ap.add_argument('snapshot');ap.add_argument('--output',required=True)
    args=ap.parse_args()
    data=json.loads(Path(args.snapshot).read_text())
    if data.get('ok') is not True: raise SystemExit('需要成功的完整 get 快照')
    note=data['result']
    if note.get('attachmentsUnavailable') or note.get('attachments'):raise SystemExit('附件笔记不可中转')
    value=export_markdown(note['html'])
    with open(args.output,'x',encoding='utf-8') as f:
        import os
        os.chmod(args.output,0o600);f.write(value)
    print('Markdown 导出及往返核验通过')

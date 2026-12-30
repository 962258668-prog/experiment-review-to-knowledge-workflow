"""Static HTML checks only; no network, scientific or visual verification."""
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


class ReportParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.anchors = []
        self.resources = []
        self.issues = []
        self.warnings = []
        self.svg_depth = 0
        self.svgs = []
        self.current_svg = None
        self.has_charset = False
        self.has_viewport = False
        self.has_lang = False
        self.title_depth = 0
        self.page_title = ''
        self.svg_title_depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.append(a['id'])
        if tag == 'html':
            self.has_lang = bool(a.get('lang'))
        if tag == 'meta':
            self.has_charset |= a.get('charset', '').lower() == 'utf-8'
            self.has_viewport |= a.get('name', '').lower() == 'viewport'
        if tag == 'svg':
            if not self.svg_depth:
                self.current_svg = {'viewbox': bool(a.get('viewbox')), 'title': ''}
                self.svgs.append(self.current_svg)
            self.svg_depth += 1
        if tag == 'title':
            if self.svg_depth:
                self.svg_title_depth += 1
            else:
                self.title_depth += 1
        href = a.get('href', a.get('xlink:href', ''))
        if href.startswith('#') and len(href) > 1:
            self.anchors.append(unquote(href[1:]))
        if tag == 'a' and a.get('target') == '_blank':
            if 'noopener' not in a.get('rel', '').split():
                self.warnings.append('new_window_without_noopener')
        for key in ('href', 'src', 'xlink:href'):
            value = a.get(key, '')
            if urlsplit(value).scheme.lower() in ('javascript', 'vbscript'):
                self.issues.append('unsafe_url:' + tag)
        if tag in ('iframe', 'object', 'embed'):
            self.issues.append('nested_or_embedded_context:' + tag)
        if tag in ('img', 'script', 'source', 'video', 'audio', 'image', 'use', 'input'):
            for key in ('src', 'srcset', 'poster', 'href', 'xlink:href'):
                if a.get(key):
                    self.resources.append(a[key])
        if tag == 'link' and set(a.get('rel', '').split()) & {'stylesheet', 'preload', 'modulepreload', 'icon'}:
            self.resources.append(href)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == 'title':
            if self.svg_depth:
                self.svg_title_depth = max(0, self.svg_title_depth - 1)
            else:
                self.title_depth = max(0, self.title_depth - 1)
        if tag == 'svg':
            self.svg_depth = max(0, self.svg_depth - 1)

    def handle_data(self, data):
        if self.title_depth:
            self.page_title += data
        if self.svg_title_depth and self.current_svg is not None:
            self.current_svg['title'] += data


def validate(path, template=False):
    text = path.read_text(encoding='utf-8-sig')
    parser = ReportParser()
    parser.feed(text)
    issues = parser.issues
    duplicate_ids = [k for k, v in Counter(parser.ids).items() if v > 1]
    missing_anchors = sorted(set(parser.anchors) - set(parser.ids))
    if duplicate_ids:
        issues.append('duplicate_ids')
    if missing_anchors:
        issues.append('missing_anchor_targets')
    for label, flag in [('utf8_charset', parser.has_charset), ('viewport', parser.has_viewport), ('html_lang', parser.has_lang), ('page_title', bool(parser.page_title.strip()))]:
        if not flag:
            issues.append('missing_' + label)
    placeholders = sorted(set(re.findall(r'\{\{[^{}]+\}\}', text)))
    if placeholders and not template:
        issues.append('unresolved_template_placeholders')
    # Inline data and same-document fragments work offline; ordinary resources do not.
    dependencies = [r for r in parser.resources if not r.startswith(('data:', '#'))]
    css = '\n'.join(re.findall(r'<style\b[^>]*>(.*?)</style>', text, re.S | re.I))
    css += '\n' + '\n'.join(re.findall(r'\bstyle\s*=\s*[\"\x27](.*?)[\"\x27]', text, re.S | re.I))
    for match in re.finditer(r'url\(\s*([\"\x27]?)(.*?)\1\s*\)', css, re.I | re.S):
        resource = match.group(2).strip()
        if resource and not resource.startswith(('data:', '#')):
            dependencies.append(resource)
    if re.search(r'@import\b', css, re.I):
        issues.append('css_import_requires_review')
    if dependencies:
        issues.append('nonembedded_asset_dependencies')
    for i, svg in enumerate(parser.svgs, 1):
        if not svg['viewbox']:
            issues.append(f'svg_{i}_missing_viewbox')
        if not svg['title'].strip():
            parser.warnings.append(f'svg_{i}_missing_accessible_title')
    if not parser.svgs:
        parser.warnings.append('no_inline_svg_check_route_requirement')
    return {'passed': not issues, 'path': str(path.resolve()), 'mode': 'template' if template else 'report', 'issue_count': len(issues), 'issues': issues, 'warnings': parser.warnings, 'duplicate_ids': duplicate_ids, 'missing_anchors': missing_anchors, 'asset_dependencies': dependencies, 'svg_count': len(parser.svgs), 'placeholder_count': len(placeholders), 'limits': 'Static checks only; source coverage, calculations, scientific claims, dynamic network requests, external URL availability and browser/print rendering require separate verification.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('html', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--template', action='store_true', help='Permit template placeholders only for template validation.')
    args = p.parse_args()
    result = validate(args.html, args.template)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + '\n', encoding='utf-8')
    print(rendered)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

import os
import re
import shutil
import sys
from collections import namedtuple
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Union, Any, Sequence

import markdown as markdown
import requests as requests
from jinja2 import Template
from markdown.extensions.codehilite import CodeHiliteExtension
from markdown.extensions.fenced_code import FencedCodeExtension
from markdown.extensions.tables import TableExtension
from staticjinja import Site, staticjinja

markdowner = markdown.Markdown(output_format="html",
                               extensions=[FencedCodeExtension(), CodeHiliteExtension(), TableExtension()])


def base(template):
    return {
        'template_date': _get_today(),
        'title'        : 'Daniel Kratzerts SC-XRD tools',
    }


def _get_modified_date(os_path: Path) -> str:
    return datetime.fromtimestamp(os_path.stat().st_mtime).strftime('%Y-%m-%d')


def _get_today() -> str:
    return datetime.now().strftime('%Y-%m-%d')


# Version formats as used in the changelog files of FinalCif, StructureFinder and DSR:
# 'v180', '244', '222-1' (revision of 222), '1.7.7' and '1.7.1-1'.
_VERSION_RE = re.compile(r'(?<![A-Za-z0-9.])v?(\d+(?:\.\d+)*)(?:-(\d+)(?![A-Za-z0-9]))?')


def _version_key(path: Path) -> tuple[tuple[int, ...], int]:
    """
    Extracts the version number from a file name like 'FinalCif-setup-x64-v180.exe' or 'DSR-setup-222-1.exe'.
    Numbers attached to letters (e.g. x64, win7) are ignored. The last matching number is the version.
    Returns (version, revision), so that '222-1' is newer than '222' and '180' is newer than '1.7.7'.
    """
    matches = _VERSION_RE.findall(path.stem)
    if not matches:
        return (0,), 0
    version, revision = matches[-1]
    return tuple(int(x) for x in version.split('.')), int(revision or 0)


def _get_executables(base_path: Path, pattern: str) -> list[Path]:
    """Returns all files matching pattern, sorted by version number, newest first."""
    paths = [p for p in Path(outpath).joinpath(base_path).glob(pattern) if _is_there(p)]
    return sorted(paths, key=_version_key, reverse=True)


def _is_there(file):
    return file.is_file() and file.exists()


def _get_version_number(base_path):
    version_txt = Path(outpath).joinpath(base_path, 'version.txt')
    if version_txt.exists() and version_txt.is_file():
        return version_txt.read_text(encoding='utf-8')
    else:
        return '0'


def md_to_html(template: Template):
    """
    This method makes the html file available in the jinja2 context as 'name_htl'.
    So, there is only a tiny html file that displays the name_html context.

    {% extends '_base.html' %}
    <!-- The content of this file is directly converted from markdown -->
    {% block content %}
        {{ fragmentdb_html }}
    {% endblock content %}
    """
    markdown_path = Path(template.filename)
    if 'fastmolwidgetjs' in str(markdown_path):
        markdown_path.with_suffix(".html").touch()
    if not markdown_path.with_suffix(".html").exists():
        print(f'Warning, you need to add a small templates/{markdown_path.with_suffix(".html").name} '
              f'file in order to make this to work:')
        print(md_to_html.__doc__)
        sys.exit()

    markdown_content = markdown_path.read_text(encoding='utf-8')
    converted = markdowner.convert(markdown_content)

    # Standard-Kontext für alle .md Dateien
    context = {markdown_path.stem + '_html': converted,
               'template_date': _get_today()}
    context = handle_second_md_file(context, markdown_path)
    return context


def handle_second_md_file(context: dict[str, str], markdown_path: Any):
    # Sonderfall: Wenn es die fastmolwidget.md ist, holen wir das JS-Readme dazu
    if markdown_path.stem == 'fastmolwidget':
        js_path = markdown_path.with_name('fastmolwidgetjs.md')
        if js_path.exists():
            markdowner.reset()  # Wichtig, damit der Parser nicht stolpert
            js_converted = markdowner.convert(js_path.read_text(encoding='utf-8'))
            context['fastmolwidgetjs_html'] = js_converted
        else:
            context['fastmolwidgetjs_html'] = ""
    return context


def render_md(site: 'Site', template: Template, **kwargs):
    # i.e. posts/post1.md -> build/posts/post1.html
    html_filename = Path(template.name).with_suffix(".html")
    out = site.outpath / html_filename
    # Compile and stream the result
    site.get_template(html_filename).stream(**kwargs).dump(str(out), encoding="utf-8")


def dsr(_: Template) -> dict:
    context = {}
    base_path = Path('./files/dsr')
    windows = _get_executables(base_path, 'DSR-setup*.exe')
    mac = _get_executables(base_path, 'DSR*.dmg')
    files = _get_files_context(windows=windows, mac=mac)
    item = namedtuple('item', 'name, date, system')
    files.append(item(name='<a href=files/dsr/docs/index.html#installation target=_blank>manual installation</a>',
                      date='',
                      system="Other non-Windows systems"))
    context.update(
        {'version'  : _get_version_number(base_path),
         'link_base': base_path,
         'files'    : files
         }
    )
    print('Rendering DSR')
    return context


def structurefinder(template):
    context = {}
    base_path = Path('./files/structurefinder/')
    windows = _get_executables(base_path, 'StructureFinder-*.exe')
    mac = _get_executables(base_path, 'StructureFinder*macos.app.zip')
    zip_file = _get_executables(base_path, 'strf_cmd*.zip')
    files = _get_files_context(windows=windows, mac=mac, other1=zip_file)
    context.update(
        {'version'  : _get_version_number(base_path),
         'link_base': base_path,
         'files'    : files
         })
    print('Rendering StructureFinder')
    return context


def finalcif(template):
    context = {}
    base_path = Path('./files/finalcif')
    windows = _get_executables(base_path, 'FinalCif-setup-x64-*.exe')
    mac = _get_executables(base_path, 'Finalcif*macos.app.zip')
    files = _get_files_context(windows=windows, mac=mac)
    item = namedtuple('item', 'name, date, system')
    files.append(item(name='<a href=files/finalcif/docs/index.html#any-system target=_blank>manual installation</a>',
                      date='',
                      system="Other non-Windows systems"))
    context.update(
        {'version'  : _get_version_number(base_path),
         'link_base': base_path,
         'files'    : files
         }
    )
    print('Rendering FinalCif')
    return context


def _get_files_context(windows: Sequence[Path] = (), mac: Sequence[Path] = (), other1: Sequence[Path] = (),
                       windows_version=10):
    """
    Returns all files of all systems ordered by version number (newest first).
    Files with the same version keep the system order below.
    """
    item = namedtuple('item', 'name, date, system')
    systems = [
        (windows, f'Windows {windows_version} and up'),
        (mac, 'MacOS 11.6'),
        (other1, 'Web Interface'),
    ]
    paths = [(path, system) for files, system in systems for path in files if _is_there(path)]
    paths.sort(key=lambda p: _version_key(p[0]), reverse=True)
    return [item(name=path.name, date=_get_modified_date(path), system=system) for path, system in paths]


def copy_new_files_and_pics(outpath):
    # Copy pictures:
    print('---> Copy pictures and files to', Path(outpath).resolve())
    _sync_dir(src_dir=Path('./dkratzert/pictures'), dst_dir=Path(outpath))
    # Copy files verbose:
    src_dir = Path('./dkratzert/files')
    dst_dir = Path(outpath)
    print('Syncing {} into {}'.format(src_dir, dst_dir))
    print('\n-> Copy executables:')
    _sync_dir(src_dir, dst_dir)
    try:
        shutil.copy2('./dkratzert/pictures/favicon.png', Path(outpath))
        shutil.copy2('./dkratzert/pictures/favicon.ico', Path(outpath))
    except FileNotFoundError:
        print('\nWarning!! Favicons not found! -------------------------------\n')
    with suppress(Exception):
        shutil.copy2(list(Path('../').glob('google*.html'))[0], Path(outpath))
    print('------------')


def _sync_dir(src_dir: Union[str, Path], dst_dir: Union[str, Path]) -> None:
    """Replacement for 'rsync -rumv --delete-after src_dir dst_dir'."""
    src_dir = Path(src_dir)
    if not src_dir.is_dir():
        print(f'Warning: {src_dir} does not exist, nothing to sync.')
        return
    target = Path(dst_dir) / src_dir.name

    def copy_if_newer(src: str, dst: str) -> None:
        if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
            shutil.copy2(src, dst)
            print(dst)

    shutil.copytree(src_dir, target, copy_function=copy_if_newer, dirs_exist_ok=True)
    # Delete files that are no longer in the source:
    for path in sorted(target.rglob('*'), reverse=True):
        if not (src_dir / path.relative_to(target)).exists():
            print('deleting', path)
            shutil.rmtree(path) if path.is_dir() else path.unlink()

def _fetch_and_write(url: str, dest: Path) -> None:
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        dest.write_bytes(r.content)
    except requests.RequestException as e:
        print(f'Warning: Could not fetch {url}: {e}')


def get_shelxfile_readme():
    _fetch_and_write(
        'https://raw.githubusercontent.com/dkratzert/ShelXFile/master/README.md',
        Path('dkratzert/templates/shelxfile.md'),
    )


def get_fastmolwidget_readme():
    _fetch_and_write(
        'https://raw.githubusercontent.com/dkratzert/Fastmolwidget/main/README.md',
        Path('dkratzert/templates/fastmolwidget.md'),
    )
    _fetch_and_write(
        'https://raw.githubusercontent.com/dkratzert/Fastmolwidget/main/src/fastmolwidget/web/js/README.md',
        Path('dkratzert/templates/fastmolwidgetjs.md'),
    )


def get_fragmentdb_readme():
    _fetch_and_write(
        'https://raw.githubusercontent.com/dkratzert/FragmentDB/master/help/fragmentdb.md',
        Path('dkratzert/templates/fragmentdb.md'),
    )


def get_finalcif_changelog():
    _fetch_and_write(
        'https://raw.githubusercontent.com/dkratzert/FinalCif/master/docs/changelog.txt',
        Path('dkratzert/templates/fcchangelog.md'),
    )


def get_strf_changelog():
    _fetch_and_write(
        'https://raw.githubusercontent.com/dkratzert/StructureFinder/master/docs/changes.txt',
        Path('dkratzert/templates/strfchangelog.md'),
    )


def get_dsr_changelog():
    _fetch_and_write(
        'https://raw.githubusercontent.com/dkratzert/DSR/master/docs/changelog.txt',
        Path('dkratzert/templates/dsrchangelog.md'),
    )


if __name__ == "__main__":
    if sys.platform == 'linux':
        os.system('git pull')
        outpath = '/var/www/html/'
    else:
        outpath = 'rendered'

    get_fragmentdb_readme()
    get_shelxfile_readme()
    get_fastmolwidget_readme()
    get_finalcif_changelog()
    get_strf_changelog()
    get_dsr_changelog()

    site = Site.make_site(searchpath='dkratzert/templates',
                          outpath=outpath,
                          staticpaths=["static/bootstrap-5.3.1/",
                                       "static/custom"],
                          contexts=[(r'.*\.html', base),
                                    ('structurefinder.html', structurefinder),
                                    ('dsr.html', dsr),
                                    ('finalcif.html', finalcif),
                                    (r".*\.md", md_to_html),
                                    ],
                          rules=[(r".*\.md", render_md)],
                          mergecontexts=True,
                          )
    copy_new_files_and_pics(outpath)
    # enable automatic reloading
    # site.render(use_reloader=True)
    site.render()

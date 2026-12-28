"""Files that are no code. A change of only these needs no mutation test. Unknown kinds can be code."""

import re
from collections.abc import Iterable
from pathlib import PurePosixPath

DOCUMENTATION, IMAGES, SETTINGS = "documentation", "images", "settings or data files"

ENDINGS = {
    DOCUMENTATION: ".md .markdown .rst .adoc .txt .pdf",
    IMAGES: ".png .jpg .jpeg .gif .svg .webp .ico",
    SETTINGS: (
        ".yml .yaml .json .jsonc .json5 .toml .ini .cfg .conf .properties .xml .csv .tsv .lock .sum "
        ".neon .csproj .sln .code-workspace .dockerfile"
    ),
}
BY_ENDING = {ending: kind for kind, endings in ENDINGS.items() for ending in endings.split()}
DOCUMENTS = frozenset("README LICENSE LICENCE COPYING NOTICE AUTHORS CONTRIBUTORS CHANGELOG".split())
SETTINGS_NAMES = frozenset(
    "dockerfile containerfile jenkinsfile codeowners go.mod .gitignore .gitattributes .gitmodules "
    ".gitkeep .git-blame-ignore-revs .dockerignore .editorconfig .env .npmrc .npmignore .nvmrc "
    ".node-version .python-version .php-version .ruby-version .java-version .tool-versions "
    ".sdkmanrc .yarnrc .browserslistrc .prettierrc .prettierignore .eslintrc .eslintignore "
    ".stylelintrc .babelrc .swcrc .flake8 .pylintrc .coveragerc .mailmap".split()
)
# .env.example and Dockerfile.dev. Another ending can be that of a programming language.
VARIANT = re.compile(
    r"(\.env|dockerfile|containerfile)(\.(example|sample|template|dist|defaults?|local|dev|develop|"
    r"development|test|testing|ci|qa|stage|staging|prod|production|release|debug|build|base))+"
)
CODE = frozenset(
    ".js .mjs .cjs .jsx .ts .tsx .mts .cts .vue .svelte .php .py .java .kt .scala .groovy .cs".split()
)


def kind_of(path: str) -> str | None:
    """What a file is, if it is known not to be code."""
    file = PurePosixPath(path)
    name, ending = file.name.lower(), file.suffix.lower()
    if name == "cmakelists.txt":
        return None
    if name in SETTINGS_NAMES or re.match(r"(requirements|constraints).*\.txt$", name):
        return SETTINGS
    if VARIANT.fullmatch(name):
        return SETTINGS
    # Settings can be code: x.dist is what its first ending says.
    if ending == ".dist":
        return kind_of(str(file.with_suffix(""))) if file.stem else None
    if not ending:
        return DOCUMENTATION if file.name.upper() in DOCUMENTS else None
    return BY_ENDING.get(ending)


def said(paths: Iterable[str]) -> str:
    """ "documentation and images", for files of which all have a kind."""
    kinds = {kind_of(path) for path in paths}
    names = [kind for kind in ENDINGS if kind in kinds]
    return " and ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))

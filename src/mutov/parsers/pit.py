"""PIT mutations.xml reports. PIT names a source file by its package, without the source folder,
and mutates bytecode, so there is no replacement code, only a description."""

from collections import Counter

from mutov.evidence import declared_before
from mutov.model import FileMutation, InputError, Mutant, MutationReport, Status
from mutov.parsers import numbers
from mutov.parsers.statuses import unknown_statuses
from mutov.parsers.xml import events

STATUSES = {
    "KILLED": Status.KILLED,
    "SURVIVED": Status.SURVIVED,
    "NO_COVERAGE": Status.NO_COVERAGE,
    "TIMED_OUT": Status.TIMEOUT,
    # PIT counts this as detected too: like an endless loop, the mutant used up a resource.
    "MEMORY_ERROR": Status.TIMEOUT,
    "NON_VIABLE": Status.COMPILE_ERROR,
    "RUN_ERROR": Status.RUNTIME_ERROR,
    "STARTED": Status.PENDING,
    "NOT_STARTED": Status.PENDING,
}


def parse(data: bytes | str) -> MutationReport:
    report = MutationReport()
    unknown: Counter[str] = Counter()
    methods: dict[str, set[tuple[str, int]]] = {}
    about: dict[str, str] = {}
    for event in events(data):
        if event.is_start:
            if event.name == "mutation":
                about = dict(event.attributes)
        elif event.name == "mutation":
            if about.get("status", "KILLED") not in STATUSES:
                unknown[about["status"]] += 1
                continue
            mutant = _mutant(about)
            report.files.setdefault(mutant.file, FileMutation()).mutants.append(mutant)
            if mutant.start_line:
                place = about.get("mutatedMethod", ""), mutant.start_line
                methods.setdefault(mutant.file, set()).add(place)
        else:
            about[event.name] = event.text.strip()
    for path, places in methods.items():
        report.files[path].fits.append(declared_before(places))
    report.modules = {path: (path, "") for path in report.files}
    report.warnings += unknown_statuses(unknown)
    return report


def _mutant(about: dict[str, str]) -> Mutant:
    try:
        owner = about["mutatedClass"]
        package = owner.rpartition(".")[0].replace(".", "/")
        # Compiler-made code can have line 0. It counts in the score but belongs to no line.
        line = numbers.whole(about["lineNumber"], 0, numbers.LAST_LINE)
        mutator = about["mutator"].rpartition(".")[2]
        if not about["sourceFile"]:
            raise ValueError("sourceFile is empty")
        return Mutant(
            id=(
                f"{owner}.{about.get('mutatedMethod', '')}{about.get('methodDescription', '')}"
                f"#{about.get('index', '')}.{mutator}"
            ),
            file=f"{package}/{about['sourceFile']}" if package else about["sourceFile"],
            start_line=line,
            end_line=line,
            mutator=mutator,
            replacement=None,
            status=STATUSES[about["status"]],
            description=about.get("description") or None,
            has_stable_id=True,
        )
    except KeyError as error:
        raise InputError(f"The PIT report has a mutation with a missing {error}.") from error
    except ValueError as error:
        raise InputError(f"The PIT report has a mutation that is not valid: {error}.") from error

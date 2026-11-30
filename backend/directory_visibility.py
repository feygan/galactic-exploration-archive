"""Keep directory removals local to the Archive's campaign record."""

from source import ArchiveError


def removed_ids(record, kind):
    return set(record.get("removedDirectoryEntries", {}).get(kind, ()))


def set_removed(record, kind, identifier, removed):
    if type(removed) is not bool:
        raise ArchiveError("input_invalid", "Choose whether to remove or restore the directory entry.")
    entries = removed_ids(record, kind)
    if removed:
        entries.add(identifier)
    else:
        entries.discard(identifier)
    directory = record.setdefault("removedDirectoryEntries", {})
    if entries:
        directory[kind] = sorted(entries)
    else:
        directory.pop(kind, None)

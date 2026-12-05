"""Promotion: a subject saved in enough projects also holds everywhere.

Decision 0012: a new entry starts as "this project" and becomes "everywhere"
when seen in promoteAfterProjects different projects. The project entries
stay; the everywhere entry carries the newest text and names each project.
Decision 0043: reaching that many projects only asks the person; the everywhere
entry is saved after their yes.
"""
from record import facts


def holders(home, subject):
    """Returns the project keys holding a current project entry for subject.

    Args:
        home: the memory home.
        subject: the entry's subject.

    Returns:
        A sorted list of (project key, that entry's source).
    """
    found = {}
    for path in facts.all_files(home):
        header = facts.read(path)[0]
        if (header.get('scope') != facts.PROJECT
                or header.get('kind') != facts.LASTING
                or header.get('status') != 'current'
                or not header.get('project')):
            continue
        if (header.get('subject') == subject
                or subject in (header.get('aliases') or [])):
            found.setdefault(header['project'], header.get('source'))
    return sorted(found.items())


def question(subject, found, text, answer):
    """Returns the question asking the person to make subject hold everywhere.

    Args:
        subject: the entry's subject.
        found: holders(...) of the subject.
        text: the newest text.
        answer: how the person answers (waiting.how_to_answer).
    """
    projects = ', '.join(key for key, _ in found)
    return (f'"{subject}" is now saved in {len(found)} projects '
            f'({projects}): "{text}". Make it hold in every project? '
            f'{answer}')


def source_line(found):
    """Returns the source of a promoted entry, naming each project."""
    projects = ', '.join(f'{key} ({source})' for key, source in found)
    return f'promoted: saved in projects {projects}'

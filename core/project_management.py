"""Déplacement et mise à la corbeille des projets ATK."""

import shutil
from pathlib import Path

from .project import Project, ProjectError, open_project
from .project_locations import forget_location, replace_location


def move_project(project: Project, destination: Path) -> Project:
    source = project.root
    destination = Path(destination).expanduser().absolute()
    if destination == source or destination.is_relative_to(source):
        raise ProjectError("Choisissez un autre dossier de destination.")
    if not destination.is_dir():
        raise ProjectError("Le dossier de destination est introuvable.")
    target = destination / source.name
    if target.exists() or target.is_symlink():
        raise ProjectError(f"Le dossier « {target.name} » existe déjà à destination.")
    shutil.move(str(source), str(target))
    replace_location(source, target)
    return open_project(target)


def forget_project(project: Project) -> None:
    forget_location(project.root)

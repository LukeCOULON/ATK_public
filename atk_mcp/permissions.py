"""Niveaux d'autorisation des outils MCP."""

from __future__ import annotations

LEVELS = {"read": 0, "development": 1, "advanced": 2}
LABELS = {"read": "Lecture", "development": "Développement", "advanced": "Avancé"}

_READ = """get_project_info get_file_tree read_file search_files search_code get_file_changes
get_project_stats get_environment get_processes get_exit_code get_output get_errors
get_warnings get_traceback get_console get_logs get_error_history get_python_version
get_venv_status list_dependencies check_dependencies get_test_results check_syntax lint_code
list_backups compare_backups get_backup_info get_cpu_usage get_ram_usage get_disk_usage
get_used_ports get_execution_time get_gpu_usage""".split()
_DEVELOPMENT = """run_python start_application stop_application restart_application run_tests
check_conflicts generate_requirements create_backup get_coverage benchmark open_page take_screenshot click_element fill_input scroll_page get_dom get_browser_errors get_network_errors test_responsive get_performance reload_page""".split()
_ADVANCED = ["create_venv", "install_dependencies", "restore_backup"]

REQUIRED = {**dict.fromkeys(_READ, "read"), **dict.fromkeys(_DEVELOPMENT, "development"),
            **dict.fromkeys(_ADVANCED, "advanced")}
# Outils exigeant en plus l'accord d'un humain, à chaque appel.
NEEDS_CONFIRMATION = frozenset(_ADVANCED + ["get_coverage", "benchmark", "run_python", "start_application", "restart_application", "run_tests", "generate_requirements", "open_page", "click_element", "fill_input"])


def allowed(tool: str, level: str) -> bool:
    return LEVELS[level] >= LEVELS[REQUIRED[tool]]

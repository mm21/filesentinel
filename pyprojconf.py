from pyprojkit import (
    GitHubConfig,
    PreflightWorkflowConfig,
    ProjectConfig,
    PythonVersions,
    ReleaseWorkflowConfig,
    RequiresPython,
    create_recommended_tools,
)

config = ProjectConfig(
    packages="filesentinel",
    description="Integrity monitoring and repair toolkit for long-term file archives",
    requires_python=RequiresPython((3, 12)),
    pinned_python=PythonVersions(3, (12, 14)),
    tools=create_recommended_tools(),
    typed=True,
    python_version_file=True,
    uv_build_backend=True,
    github=GitHubConfig(
        repo="mm21/filesentinel",
        apt_packages=("par2",),  # needed by tests
        preflight_workflow=PreflightWorkflowConfig(),
        release_workflow=ReleaseWorkflowConfig(),
    ),
    process_readme=True,
)

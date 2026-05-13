.EXPORT_ALL_VARIABLES:
.PHONY: clean git_repos venv docs

toolbox_setup: clean git_repos venv

dev_toolbox_setup: dev_clean venv

clean:
	@echo "Remove .git directory ..."
	if exist .git ( rmdir .git /q /s )
	@echo "Remove poetry.lock file ..."
	if exist poetry.lock ( del poetry.lock /q /s )

dev_clean:
	@echo "Remove pre-commit hooks from .git directory ..."
	if exist .git\\hooks ( rmdir .git\\hooks /q /s )
	@echo "Remove poetry.lock file ..."
	if exist poetry.lock ( del poetry.lock /q /s )

git_repos:
	@echo "Initialize git ..."
	git init

venv:
	@echo "Create virtual environment ..."
	poetry install --no-root
	@echo "Set up pre-commit ..."
	poetry run pre-commit install
	@echo "Updade pre-commit hooks ..."
	poetry run pre-commit autoupdate

docs:
	@echo "Remove existing docs directory ..."
	@if exist docs ( rmdir docs /q /s )
	@echo "Create updated html documentation in docs directory ..."
	poetry run pdoc src -o docs --force --html

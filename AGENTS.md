# AGENTS.md

## Core Principles

Code must be clean, organized, readable, and maintainable. Follow these principles in every change.

### 1. Simplicity
- Always prefer the simplest solution that correctly solves the problem.
- Avoid unnecessary complexity, abstractions, patterns, and dependencies.
- Do not over-engineer. Solve the actual problem, not imaginary future problems.

### 2. Code Quality
- Write clean, readable, and consistent code.
- Choose names carefully. Every variable, function, class, and module must have a clear and meaningful name.
- Keep responsibilities focused and code properly organized.
- Follow the existing project structure and conventions.

### 3. Comments
- Avoid unnecessary comments.
- Write self-explanatory code that does not need comments.
- Add comments only when they explain something genuinely non-obvious.

### 4. Documentation
- Keep documentation complete, accurate, and up to date.
- Document architecture, important decisions, complex workflows, and public interfaces.
- Update documentation whenever related code or behavior changes.

### 5. Changes
- Understand the existing code before making changes.
- Avoid unnecessary modifications to unrelated parts of the project.
- Do not introduce complexity just to make code look more sophisticated.
- Prefer small, focused, and consistent changes.

### 6. Git Restrictions
- Never execute Git commands under any circumstances.
- Do not run `git status`, `git diff`, `git log`, `git add`, `git commit`, `git push`, `git pull`, or any other Git command.
- Do not create, modify, delete, or manage branches, commits, tags, or repositories.
- Do not modify Git configuration or Git hooks.
- Never attempt to inspect or manipulate Git history.
- All Git-related operations and decisions are exclusively the user's responsibility.
- If a task appears to require a Git operation, explain it to the user and let them handle it.

**Final Rule:** Every solution must prioritize simplicity, clarity, consistency, and maintainability. Keep everything organized. Git is entirely under the user's control.
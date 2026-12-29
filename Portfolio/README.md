# Ejisay Naik — Personal Portfolio

A responsive, dependency-free portfolio for Ejisay Naik, showcasing data science, AI/ML, business analytics and operations research work. Project descriptions are curated from the linked source repositories; each case study distinguishes actual experiments, designs and limitations.

## Local preview

From this directory:
```sh
python -m http.server 8080
```
Open http://localhost:8080. Serve over HTTP instead of double-clicking the HTML, because the project cards load from `projects.json`.

## Render

Create a Static Site from `ejnaik/ProjectFiles`, branch `main`, root directory `Portfolio`. Build command: `test -f index.html && test -f projects.json`. Publish directory: `.`. No runtime server, package install, environment variables or secrets are required.

## Maintenance

- `index.html`: education, profile and technical skills
- `projects.json`: project copy, categories, source and demo URLs, documented facts
- `styles.css`: responsive layout and theme
- `app.js`: category filters, search and accessible dialogs
- `assets/portrait.webp`: portrait supplied for this portfolio

The three external demo links are separately hosted applications; their availability is independent of this static website.

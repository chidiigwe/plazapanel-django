# PlazaPanel Phase 20 — Website Deployment Tools

Phase 20 adds ZIP-based website deployment for each provisioned site.

## Highlights

- Upload a `.zip` website package.
- Deploy into the website `public_html` directory.
- Optionally clear existing files before deployment.
- Optionally create a pre-deployment backup.
- Block unsafe ZIP paths, hidden files, traversal, shell scripts, and service files.
- Record deployment actions in Task Logs.

## Testing

Use a small ZIP containing `index.html`, CSS, images, or PHP files. For the current live test site, use:

```text
russia.websiteplaza.net
```

Go to:

```text
Websites → russia.websiteplaza.net → Deploy ZIP
```

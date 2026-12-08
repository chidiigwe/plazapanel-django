# PlazaPanel MVP Testing Plan

## 1. Local desktop testing

Purpose: verify Django UI, permissions, forms, records, and task logs.

Do not enable real provisioning.

```bash
python manage.py test accounts server tasklog websites databases sslmanager backups
```

## 2. LXD container testing

Purpose: verify real server actions in a safe environment.

Recommended container:

```bash
lxc launch ubuntu:24.04 plazapanel-test
lxc exec plazapanel-test -- bash
```

Install services inside the container:

```bash
apt update
apt install -y nginx mariadb-server php-fpm certbot python3 python3-venv python3-pip
```

Enable one provisioning area at a time.

## 3. Disposable VPS testing

Purpose: verify public IP, DNS, real Nginx, real SSL, and production install.

Use a small VPS only after LXD tests pass.

## 4. What to test first

1. Login/profile/password/logout
2. Server dashboard
3. Website record creation
4. Website provisioning in LXD/VPS
5. Database record creation
6. MariaDB provisioning
7. SSL staging certificate
8. File backup
9. Database backup
10. Permissions with normal client user

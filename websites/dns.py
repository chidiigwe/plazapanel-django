"""Phase 29 DNS helper utilities for managed hosting guidance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from django.conf import settings


@dataclass(frozen=True)
class DNSRecord:
    record_type: str
    name: str
    value: str
    proxy: str
    purpose: str
    required: bool = True


@dataclass(frozen=True)
class DNSGuidance:
    domain: str
    root_domain: str
    is_subdomain: bool
    public_ip: str
    container_ip: str
    panel_domain: str
    records: list[DNSRecord]
    cloudflare_notes: list[str]
    host_proxy_notes: list[str]
    verification_commands: list[str]


def _public_ip() -> str:
    return getattr(settings, 'PLAZAPANEL_PUBLIC_IP', '') or '104.225.219.37'


def _container_ip() -> str:
    return getattr(settings, 'PLAZAPANEL_CONTAINER_IP', '') or '10.42.0.191'


def _root_domain(domain: str) -> str:
    parts = domain.split('.')
    if len(parts) <= 2:
        return domain
    return '.'.join(parts[-2:])


def _record_name_for_domain(domain: str) -> str:
    root = _root_domain(domain)
    if domain == root:
        return '@'
    suffix = '.' + root
    if domain.endswith(suffix):
        return domain[:-len(suffix)]
    return domain


def build_dns_guidance(website) -> DNSGuidance:
    domain = website.domain
    root = _root_domain(domain)
    is_subdomain = domain != root
    public_ip = _public_ip()
    container_ip = _container_ip()
    record_name = _record_name_for_domain(domain)
    panel_domain = getattr(settings, 'PLAZAPANEL_DNS_PANEL_DOMAIN', '') or 'igwe.org'

    records = [
        DNSRecord(
            record_type='A',
            name=record_name,
            value=public_ip,
            proxy='DNS only or Proxied after host vhost is ready',
            purpose=f'Point {domain} to the Website Plaza/SSDNodes host public IP.',
        ),
    ]

    if not domain.startswith('www.'):
        if is_subdomain:
            records.append(DNSRecord(
                record_type='CNAME',
                name='www.' + record_name,
                value=domain,
                proxy='Usually DNS only',
                purpose=f'Optional www alias for {domain}. Use only if the host vhost includes www.{domain}.',
                required=False,
            ))
        else:
            records.append(DNSRecord(
                record_type='CNAME',
                name='www',
                value=domain,
                proxy='Usually DNS only',
                purpose=f'Optional www alias for {domain}. Use only if the host vhost includes www.{domain}.',
                required=False,
            ))

    cloudflare_notes = [
        'Start with DNS only while testing new sites. Enable Cloudflare proxy after the host reverse proxy and SSL behavior are confirmed.',
        getattr(settings, 'PLAZAPANEL_CLOUDFLARE_MODE_NOTE', ''),
        'If Cloudflare manages SSL for the public domain, keep PlazaPanel SSL provisioning off for that site unless you intentionally want Let’s Encrypt inside the container.',
        'For WordPress behind Cloudflare/host proxy, use HTTPS on the public side and make sure the origin proxy passes X-Forwarded-Proto correctly.',
    ]

    host_proxy_notes = [
        f'Public DNS should point to the host public IP: {public_ip}.',
        f'The host reverse proxy should route {domain} to the PlazaPanel LXD container IP: {container_ip}.',
        f'Inside the container, Nginx serves the site using its generated vhost and document root: {website.document_root}.',
        'Do not point public DNS directly to the LXD private IP. The private IP only works inside the host network.',
    ]

    verification_commands = [
        f'dig +short {domain}',
        f'curl -I http://{domain}',
        f'curl -I https://{domain}',
        f'curl -I --resolve {domain}:80:{public_ip} http://{domain}',
        f'cat {website.nginx_config_path or "/etc/nginx/sites-available/plazapanel-" + domain + ".conf"}',
    ]

    return DNSGuidance(
        domain=domain,
        root_domain=root,
        is_subdomain=is_subdomain,
        public_ip=public_ip,
        container_ip=container_ip,
        panel_domain=panel_domain,
        records=records,
        cloudflare_notes=[note for note in cloudflare_notes if note],
        host_proxy_notes=host_proxy_notes,
        verification_commands=verification_commands,
    )

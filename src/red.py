"""Guardia de salida: niega por defecto toda conexión de red que no sea a la propia máquina (loopback).

Se instala al arrancar, antes de cargar el modelo. Cada intento bloqueado queda en la bitácora.
Alcance real (limitación documentada): intercepta las conexiones que hace Python (socket); no controla
lo que haga código nativo que abra sus propios sockets fuera de Python, ni el sistema operativo.
"""
import ipaddress
import socket

import auditoria

_ORIGINALES = {}
_PERMITIDOS = set()


def _es_local(host):
    if host in ("localhost", "") or host in _PERMITIDOS:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _destino(direccion):
    if isinstance(direccion, tuple) and direccion:
        return str(direccion[0]), direccion[1] if len(direccion) > 1 else None
    return str(direccion), None


class SalidaBloqueada(ConnectionRefusedError):
    pass


def _guardia_connect(original):
    def connect(sock, direccion):
        if sock.family == getattr(socket, "AF_UNIX", -1):
            return original(sock, direccion)
        host, puerto = _destino(direccion)
        if not _es_local(host):
            auditoria.registrar("conexion_saliente", destino=f"{host}:{puerto}", veredicto="bloqueado",
                                motivo="política: salida denegada por defecto (solo loopback)")
            raise SalidaBloqueada(f"Salida de red bloqueada por política: {host}:{puerto}")
        return original(sock, direccion)
    return connect


def _guardia_getaddrinfo(original):
    def getaddrinfo(host, *args, **kwargs):
        if host is not None and not _es_local(str(host)):
            auditoria.registrar("resolucion_dns", destino=str(host), veredicto="bloqueado",
                                motivo="política: salida denegada por defecto (solo loopback)")
            raise SalidaBloqueada(f"Resolución DNS bloqueada por política: {host}")
        return original(host, *args, **kwargs)
    return getaddrinfo


def instalar(permitidos=()):
    """Activa la guardia. permitidos: hosts adicionales aprobados en la política (hoy, ninguno)."""
    if _ORIGINALES:
        return
    _PERMITIDOS.update(permitidos)
    _ORIGINALES["connect"] = socket.socket.connect
    _ORIGINALES["connect_ex"] = socket.socket.connect_ex
    _ORIGINALES["getaddrinfo"] = socket.getaddrinfo
    socket.socket.connect = _guardia_connect(_ORIGINALES["connect"])
    socket.socket.connect_ex = _guardia_connect(_ORIGINALES["connect_ex"])
    socket.getaddrinfo = _guardia_getaddrinfo(_ORIGINALES["getaddrinfo"])
    auditoria.registrar("guardia_red", veredicto="activada",
                        motivo="salida denegada por defecto; permitido solo loopback",
                        detalle={"permitidos_extra": sorted(_PERMITIDOS)})


def probar_salida(host="example.com", puerto=443):
    """Intenta salir a internet. Devuelve True si la guardia lo bloqueó (lo esperado)."""
    try:
        socket.create_connection((host, puerto), timeout=3).close()
        return False
    except SalidaBloqueada:
        return True
    except OSError:
        return False        # falló por otra causa (sin red), no por la guardia

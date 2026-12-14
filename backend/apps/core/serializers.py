from rest_framework import serializers
from django.utils import timezone
from .models import (
    Adjunto,
    AuditLog,
    BloqueoSeguridad,
    ConfiguracionEmail,
    ConfiguracionIA,
    ConfiguracionSeguridad,
    Recordatorio,
)

MAX_ADJUNTO_SIZE = 5 * 1024 * 1024  # 5 MB
EXTENSIONES_PROHIBIDAS = {'.exe', '.bat', '.cmd', '.sh', '.php', '.py', '.js', '.vbs', '.msi', '.com', '.scr', '.pif'}

class AdjuntoSerializer(serializers.ModelSerializer):
    subido_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = Adjunto
        fields = '__all__'
        read_only_fields = ['id', 'subido_por', 'created_at']

    def get_subido_por_nombre(self, obj):
        if obj.subido_por:
            return f"{obj.subido_por.nombre} {obj.subido_por.apellido}".strip()
        return None

    def validate(self, attrs):
        archivo = attrs.get('archivo')
        enlace_externo = attrs.get('enlace_externo')

        if not archivo and not enlace_externo:
            raise serializers.ValidationError(
                "Debe proporcionar un archivo físico (máximo 5 MB) o un enlace externo a Google Drive/OneDrive."
            )

        if archivo:
            if archivo.size <= 0:
                raise serializers.ValidationError({
                    "archivo": "El archivo seleccionado está vacío (0 bytes)."
                })

            # Validar límite estricto de 5 MB
            if archivo.size > MAX_ADJUNTO_SIZE:
                raise serializers.ValidationError({
                    "archivo": "El archivo supera el límite de 5 MB. Por favor cargue el archivo en Google Drive e ingrese el enlace correspondiente."
                })

            # Sanitizar nombre contra path traversal y validar extensiones de riesgo (incluyendo doble extensión)
            import os
            nombre_seguro = os.path.basename(archivo.name or '').strip()
            if not nombre_seguro or nombre_seguro in {'.', '..'}:
                raise serializers.ValidationError({
                    "archivo": "Nombre de archivo inválido."
                })

            partes_nombre = nombre_seguro.lower().split('.')
            for sub_ext in partes_nombre[1:]:
                candidata = f".{sub_ext}"
                if candidata in EXTENSIONES_PROHIBIDAS:
                    raise serializers.ValidationError({
                        "archivo": f"Los archivos con extensión '{candidata}' no están permitidos por políticas de seguridad."
                    })

            # Validar firmas binarias sospechosas (ejecutables camuflados con otra extensión)
            try:
                pos = archivo.tell()
                header = archivo.read(4)
                archivo.seek(pos)
                if header.startswith(b'MZ') or header.startswith(b'\x7fELF'):
                    raise serializers.ValidationError({
                        "archivo": "El archivo contiene una cabecera de ejecutable binario no permitida por seguridad."
                    })
            except (AttributeError, IOError):
                pass

            attrs['tamanio'] = archivo.size
            if attrs.get('nombre_original'):
                attrs['nombre_original'] = os.path.basename(str(attrs['nombre_original'])).strip() or nombre_seguro
            else:
                attrs['nombre_original'] = nombre_seguro
            if not attrs.get('tipo_mime') and hasattr(archivo, 'content_type'):
                attrs['tipo_mime'] = archivo.content_type

        elif enlace_externo:
            enlace_limpio = enlace_externo.strip()
            if not (enlace_limpio.startswith('https://') or enlace_limpio.startswith('http://')):
                raise serializers.ValidationError({
                    "enlace_externo": "El enlace externo debe comenzar estrictamente con https:// o http://."
                })
            attrs['enlace_externo'] = enlace_limpio
            if not attrs.get('nombre_original'):
                attrs['nombre_original'] = 'Enlace a Google Drive / Almacenamiento Externo'
            attrs['tamanio'] = 0
            attrs['tipo_mime'] = 'text/uri-list'

        return attrs

class AuditLogSerializer(serializers.ModelSerializer):
    fecha_hora = serializers.DateTimeField(source='fecha', read_only=True)
    tabla_afectada = serializers.CharField(source='tabla', read_only=True)
    usuario_nombre = serializers.SerializerMethodField()
    campos_modificados = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            'id', 'tabla', 'tabla_afectada', 'registro_id', 'accion',
            'campo', 'valor_anterior', 'valor_nuevo', 'campos_modificados',
            'usuario_id', 'usuario_nombre', 'fecha', 'fecha_hora', 'ip_address'
        ]

    def get_usuario_nombre(self, obj):
        if obj.usuario_id:
            return f"{obj.usuario_id.nombre} {obj.usuario_id.apellido}".strip()
        return None

    def get_campos_modificados(self, obj):
        if obj.campo:
            return {
                obj.campo: {
                    'anterior': obj.valor_anterior,
                    'nuevo': obj.valor_nuevo
                }
            }
        return None

class RecordatorioSerializer(serializers.ModelSerializer):
    usuario_nombre = serializers.SerializerMethodField()
    usuario_email = serializers.SerializerMethodField()

    class Meta:
        model = Recordatorio
        fields = '__all__'
        extra_kwargs = {
            'usuario': {'required': False}
        }

    def get_usuario_nombre(self, obj):
        if obj.usuario:
            return f"{obj.usuario.nombre} {obj.usuario.apellido}".strip()
        return None

    def get_usuario_email(self, obj):
        if obj.usuario:
            return obj.usuario.email
        return None


class ConfiguracionEmailSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    tiene_password = serializers.SerializerMethodField()
    host = serializers.CharField(required=False, allow_blank=True)
    port = serializers.IntegerField(required=False, default=587)
    usuario = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = ConfiguracionEmail
        fields = [
            'id', 'proveedor', 'host', 'port', 'usuario',
            'password', 'tiene_password',
            'use_tls', 'use_ssl', 'remitente_default',
            'activo', 'created_at', 'updated_at'
        ]

    def get_tiene_password(self, obj) -> bool:
        return bool(obj.password_cifrado)

    def validate(self, attrs):
        from .views import validar_destino_email_seguro
        proveedor = attrs.get('proveedor', getattr(self.instance, 'proveedor', 'BREVO_API'))
        host = attrs.get('host', getattr(self.instance, 'host', ''))
        port = attrs.get('port', getattr(self.instance, 'port', 443 if proveedor in ('BREVO_API', 'RESEND') else 587))
        if proveedor == 'BREVO_API':
            host = host or 'api.brevo.com'
            port = 443
            attrs['use_tls'] = True
            attrs['use_ssl'] = False
            attrs['usuario'] = attrs.get('usuario', getattr(self.instance, 'usuario', '')) or 'api-key'
        elif proveedor == 'RESEND':
            host = host or 'api.resend.com'
            port = 443
            attrs['use_tls'] = True
            attrs['use_ssl'] = False
            attrs['usuario'] = attrs.get('usuario', getattr(self.instance, 'usuario', '')) or 'resend'

        pwd_ingresada = (attrs.get('password') or '').strip()
        if proveedor == 'BREVO_API' and pwd_ingresada.startswith('xsmtpsib-'):
            raise serializers.ValidationError({
                'password': (
                    "Ingresaste una clave SMTP ('xsmtpsib-...'), pero 'Brevo API HTTP v3' exige una API Key v3 ('xkeysib-...'). "
                    "En Brevo ve a SMTP & API > pestaña 'API Keys' y genera una nueva clave 'xkeysib-...'."
                )
            })
        if proveedor == 'BREVO' and pwd_ingresada.startswith('xkeysib-'):
            raise serializers.ValidationError({
                'password': (
                    "Ingresaste una API Key v3 ('xkeysib-...'). Para usarla sin bloqueos en Render, selecciona el proveedor 'Brevo API HTTP v3 (Puerto 443)'."
                )
            })

        try:
            host_seguro, puerto_seguro = validar_destino_email_seguro(host, port, proveedor=proveedor)
            attrs['host'] = host_seguro
            attrs['port'] = puerto_seguro
        except ValueError as ve:
            raise serializers.ValidationError({'host': str(ve)})
        return attrs

    def create(self, validated_data):
        password_plano = validated_data.pop('password', '')
        instance = ConfiguracionEmail(**validated_data)
        if password_plano:
            instance.set_password(password_plano)
        instance.save()
        return instance

    def update(self, instance, validated_data):
        password_plano = validated_data.pop('password', None)
        if password_plano:
            instance.set_password(password_plano)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class ProbarEmailSerializer(serializers.Serializer):
    email_destino = serializers.EmailField(required=True)


class ConfiguracionIASerializer(serializers.ModelSerializer):
    api_key = serializers.CharField(write_only=True, required=False, allow_blank=True)
    mascara_api_key = serializers.ReadOnlyField()
    tiene_api_key = serializers.ReadOnlyField()
    activo = serializers.BooleanField(default=True, required=False)
    es_predeterminado = serializers.BooleanField(default=False, required=False)

    class Meta:
        model = ConfiguracionIA
        fields = [
            'id', 'proveedor', 'nombre', 'modelo',
            'api_key', 'mascara_api_key', 'tiene_api_key',
            'es_predeterminado', 'activo', 'temperatura', 'max_tokens',
            'created_at', 'updated_at'
        ]

    def create(self, validated_data):
        api_key_plana = validated_data.pop('api_key', '')
        instance = ConfiguracionIA(**validated_data)
        if api_key_plana:
            instance.set_api_key(api_key_plana)
        instance.save()
        return instance

    def update(self, instance, validated_data):
        api_key_plana = validated_data.pop('api_key', None)
        if api_key_plana is not None and api_key_plana != '':
            instance.set_api_key(api_key_plana)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class ProbarIASerializer(serializers.Serializer):
    proveedor = serializers.ChoiceField(choices=ConfiguracionIA.PROVEEDORES)
    api_key = serializers.CharField(required=False, allow_blank=True)
    modelo = serializers.CharField(required=False, allow_blank=True)
    id = serializers.UUIDField(required=False, allow_null=True)


class ConfiguracionSeguridadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguracionSeguridad
        fields = [
            'id',
            'geoip_activo',
            'paises_permitidos',
            'ips_lista_blanca',
            'fail2ban_activo',
            'ventana_observacion_minutos',
            'max_intentos_cuenta',
            'minutos_bloqueo_cuenta',
            'max_intentos_ip_global',
            'minutos_bloqueo_ip',
            'honeypot_activo',
            'updated_at',
        ]
        read_only_fields = ['id', 'updated_at']

    def validate_paises_permitidos(self, value):
        from apps.core.services.geoip_service import parsear_codigos_pais
        codigos = parsear_codigos_pais(value)
        if not codigos:
            raise serializers.ValidationError('Debe especificar al menos un código de país ISO de 2 letras (ej. AR).')
        return codigos

    def validate_ips_lista_blanca(self, value):
        import ipaddress
        if not value:
            return ''
        tokens = [
            tok.strip()
            for linea in str(value).splitlines()
            for tok in linea.replace(';', ',').split(',')
            if tok.strip() and not tok.strip().startswith('#')
        ]
        for token in tokens:
            try:
                if '/' in token:
                    ipaddress.ip_network(token, strict=False)
                else:
                    ipaddress.ip_address(token)
            except ValueError:
                raise serializers.ValidationError(
                    f'"{token}" no es una dirección IP ni una subred CIDR válida (ej. 181.89.138.77 o 200.55.10.0/24).'
                )
        return '\n'.join(tokens)

    def validate(self, attrs):
        max_cuenta = attrs.get('max_intentos_cuenta', getattr(self.instance, 'max_intentos_cuenta', 8))
        max_ip = attrs.get('max_intentos_ip_global', getattr(self.instance, 'max_intentos_ip_global', 20))
        ventana = attrs.get('ventana_observacion_minutos', getattr(self.instance, 'ventana_observacion_minutos', 10))
        min_cuenta = attrs.get('minutos_bloqueo_cuenta', getattr(self.instance, 'minutos_bloqueo_cuenta', 15))
        min_ip = attrs.get('minutos_bloqueo_ip', getattr(self.instance, 'minutos_bloqueo_ip', 60))

        if max_cuenta < 2:
            raise serializers.ValidationError({'max_intentos_cuenta': 'El umbral por cuenta debe ser al menos 2 intentos.'})
        if max_ip < max_cuenta:
            raise serializers.ValidationError({
                'max_intentos_ip_global': 'El umbral global por IP debe ser mayor o igual al umbral por cuenta.'
            })
        if ventana < 1 or min_cuenta < 1 or min_ip < 1:
            raise serializers.ValidationError('Las ventanas y tiempos de bloqueo deben ser de al menos 1 minuto.')
        return attrs


class BloqueoSeguridadSerializer(serializers.ModelSerializer):
    tipo_display = serializers.CharField(source='get_tipo_display', read_only=True)
    pais_nombre = serializers.SerializerMethodField()
    esta_vigente = serializers.SerializerMethodField()
    minutos_restantes = serializers.SerializerMethodField()
    desbloqueado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = BloqueoSeguridad
        fields = [
            'id',
            'tipo',
            'tipo_display',
            'ip_address',
            'identificador',
            'pais',
            'pais_nombre',
            'motivo',
            'intentos',
            'activo',
            'esta_vigente',
            'minutos_restantes',
            'creado_en',
            'expira_en',
            'desbloqueado_en',
            'desbloqueado_por',
            'desbloqueado_por_nombre',
        ]
        read_only_fields = fields

    def get_pais_nombre(self, obj) -> str:
        from apps.core.services.geoip_service import obtener_nombre_pais
        return obtener_nombre_pais(obj.pais)

    def get_esta_vigente(self, obj) -> bool:
        return bool(obj.activo and obj.expira_en > timezone.now())

    def get_minutos_restantes(self, obj) -> int:
        if not obj.activo:
            return 0
        diff = (obj.expira_en - timezone.now()).total_seconds()
        if diff <= 0:
            return 0
        return max(1, int(diff // 60) + (1 if diff % 60 > 0 else 0))

    def get_desbloqueado_por_nombre(self, obj):
        if obj.desbloqueado_por:
            return f"{obj.desbloqueado_por.nombre} {obj.desbloqueado_por.apellido}".strip()
        return None




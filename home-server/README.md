# LEEME - RD Viral Studio en tu PC (v4)

1. Cierra la ventana negra vieja si está abierta y borra la carpeta vieja.
2. Descomprime el ZIP (clic derecho > Extraer todo).
3. Doble clic en INICIAR-WINDOWS.bat. La primera vez instala/descarga Python, FFmpeg y cloudflared (unos minutos). Si Windows dice "Windows protegió su PC": "Más información" > "Ejecutar de todas formas".
4. Si sale el aviso del Firewall: marca Redes privadas y pulsa Permitir.
5. La ventana negra muestra:
   - La dirección de tu Wi-Fi (http://192.168.x.x:8741/web.html)
   - LINK PARA CUALQUIER CELULAR (https://....trycloudflare.com/web.html), sirve fuera de casa
   - El PIN (6 números). Escríbelo en la app o en la web.
6. En la app: en SERVIDOR pon el link o la IP, en PIN pon el PIN, y toca "Guardar / Probar conexión".
7. En el Chrome del celular puedes entrar a http://192.168.1.146:8741 (misma Wi-Fi) y usar tu página RD Viral Studio.
8. No cierres la ventana negra mientras uses la app o la página.

Importante: el link remoto CAMBIA cada vez que enciendes el servidor. Un link fijo necesitaría un dominio propio más adelante.
El PIN está en home-server\config.txt (puedes cambiarlo ahí). PROJECT_DAYS=30 borra proyectos de más de 30 días.
Mac/Linux: bash home-server/start.sh

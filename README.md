# 🖼️ Duplicate Image Finder

Script profesional en Python para detectar y eliminar imágenes duplicadas usando hashing criptográfico (MD5) y perceptual (pHash).

## ✨ Características

- **Detección de duplicados exactos**: Mediante hash MD5
- **Detección de imágenes similares**: Mediante hash perceptual (pHash) - detecta imágenes redimensionadas, con cambios de formato o modificaciones menores
- **Alto rendimiento**: Procesamiento paralelo con todos los núcleos de CPU
- **Modo seguro (Dry Run)**: Vista previa sin modificar archivos
- **Sistema de cuarentena**: Los duplicados se mueven a una carpeta segura, no se eliminan
- **Logging profesional**: Registro detallado de operaciones

## 📋 Requisitos Previos

- Python 3.9 o superior
- pip (gestor de paquetes de Python)

## 🚀 Instalación

### 1. Clonar o descargar el proyecto

Descarga los archivos en tu directorio de trabajo.

### 2. Crear entorno virtual (recomendado)

```powershell
# Windows PowerShell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

```bash
# Linux/macOS
python3 -m venv venv
source venv/bin/activate
```

### 3. Instalar dependencias

```powershell
pip install -r requirements.txt
```

## 📖 Uso

### Sintaxis básica

```powershell
python duplicate_finder.py <carpeta_origen> [opciones]
```

### Ejemplos de uso

#### Vista previa (Dry Run) - Modo seguro

Por defecto, el script solo muestra los duplicados encontrados **sin mover ningún archivo**:

```powershell
python duplicate_finder.py "C:\Users\Usuario\Fotos"
```

#### Ejecutar y mover duplicados a cuarentena

Usa `--execute` para mover los duplicados a la carpeta de cuarentena:

```powershell
python duplicate_finder.py "C:\Users\Usuario\Fotos" --execute
```

#### Especificar carpeta de cuarentena personalizada

```powershell
python duplicate_finder.py "C:\Users\Usuario\Fotos" --execute -q "D:\Cuarentena"
```

#### Ajustar sensibilidad de detección

El umbral (threshold) controla qué tan similares deben ser dos imágenes para considerarse duplicadas:
- **Valor bajo (1-5)**: Muy estricto, solo imágenes casi idénticas
- **Valor medio (6-15)**: Balance recomendado
- **Valor alto (16-30)**: Más permisivo, puede incluir falsos positivos

```powershell
# Detección muy estricta
python duplicate_finder.py "C:\Users\Usuario\Fotos" --threshold 5

# Detección más permisiva
python duplicate_finder.py "C:\Users\Usuario\Fotos" --threshold 15
```

#### Modo verbose con archivo de log

```powershell
python duplicate_finder.py "C:\Users\Usuario\Fotos" -v --log-file resultado.log
```

#### Especificar número de workers

```powershell
python duplicate_finder.py "C:\Users\Usuario\Fotos" --workers 4
```

## ⚙️ Opciones disponibles

| Opción | Descripción |
|--------|-------------|
| `source` | **Requerido**. Carpeta con las imágenes a analizar |
| `-q, --quarantine` | Carpeta de cuarentena (default: `<source>/_quarantine`) |
| `-t, --threshold` | Umbral de similitud pHash, 0-64 (default: 10) |
| `-w, --workers` | Número de procesos paralelos (default: todos los núcleos) |
| `--execute` | Ejecutar movimiento de archivos (sin esto, solo hace vista previa) |
| `-v, --verbose` | Mostrar información detallada de debug |
| `--log-file` | Guardar log en archivo |

## 📁 Formatos soportados

- JPEG (.jpg, .jpeg)
- PNG (.png)
- GIF (.gif)
- BMP (.bmp)
- TIFF (.tiff, .tif)
- WebP (.webp)
- ICO (.ico)
- HEIC (.heic)

## 🔒 Sistema de Cuarentena

Cuando se ejecuta con `--execute`, los duplicados se mueven a una estructura segura:

```
_quarantine/
└── session_20260207_143052/
    ├── manifest.txt          # Registro de todos los archivos movidos
    ├── subcarpeta/
    │   └── imagen_duplicada.jpg
    └── otra_imagen.png
```

El archivo `manifest.txt` contiene:
- Fecha y hora de la operación
- Configuración utilizada
- Lista de grupos de duplicados con el original conservado y los archivos movidos

## 📊 Ejemplo de salida

```
2026-02-07 14:30:52 | INFO     | Source folder: C:\Users\Usuario\Fotos
2026-02-07 14:30:52 | INFO     | Quarantine folder: C:\Users\Usuario\Fotos\_quarantine
2026-02-07 14:30:52 | INFO     | pHash threshold: 10
2026-02-07 14:30:52 | INFO     | Dry run mode: ENABLED
2026-02-07 14:30:52 | INFO     | Workers: 8
2026-02-07 14:30:52 | INFO     | Discovering image files...
2026-02-07 14:30:53 | INFO     | Found 2,547 image files
2026-02-07 14:30:53 | INFO     | Computing hashes using 8 workers...
Processing images: 100%|████████████████████| 2547/2547 [01:23<00:00, 30.5file/s]
2026-02-07 14:32:16 | INFO     | Successfully processed 2,547 images
2026-02-07 14:32:16 | INFO     | Grouping images by MD5 hash...
2026-02-07 14:32:16 | INFO     | Found 89 exact duplicates (MD5 match)
2026-02-07 14:32:16 | INFO     | Finding similar images (threshold: 10)...
Comparing pHashes: 100%|████████████████████| 2458/2458 [00:45<00:00, 54.2it/s]
2026-02-07 14:33:01 | INFO     | Total duplicates: 127 (89 exact, 38 similar)

============================================================
PROCESSING SUMMARY
============================================================
Total files scanned:     2,547
Successfully processed:  2,547
Failed to process:       0
Exact duplicates found:  89
Similar images found:    38
Space recoverable:       1.23 GB
Files quarantined:       0
============================================================
```

## ⚠️ Notas importantes

1. **Siempre ejecuta primero en modo Dry Run** para revisar qué archivos serán movidos
2. Los archivos **no se eliminan permanentemente**, se mueven a cuarentena
3. El archivo **más grande** de cada grupo se considera el original y se conserva
4. Revisa la carpeta de cuarentena antes de eliminarla definitivamente

## 🐛 Solución de problemas

### Error: "ModuleNotFoundError"
```powershell
pip install -r requirements.txt
```

### Error: "Permission denied"
Ejecuta el terminal como administrador o verifica los permisos de la carpeta.

### El proceso es muy lento
- Reduce el número de workers: `--workers 2`
- Procesa carpetas más pequeñas por separado

### Muchos falsos positivos
Reduce el threshold para una detección más estricta:
```powershell
python duplicate_finder.py "C:\Fotos" --threshold 5
```

## 📄 Licencia

Uso libre para propósitos personales y comerciales.

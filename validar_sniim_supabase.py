# -*- coding: utf-8 -*-
"""
validar_sniim_supabase.py
Valida automáticamente frescura de fechas, volumen y calidad de precios
en public.sniim_precios. Sale con código 1 si detecta anomalías.
"""
import os
import sys
import datetime as dt
import psycopg2

SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL", "").strip()
MAX_DIAS_ATRASO = int(os.getenv("SNIIM_MAX_DIAS_ATRASO", "4"))
MIN_FILAS_ULTIMA_FECHA = int(os.getenv("SNIIM_MIN_FILAS", "50"))
PRECIO_MAX_RAZONABLE = float(os.getenv("SNIIM_PRECIO_MAX", "5000"))

def main():
    if not SUPABASE_DB_URL:
        print("❌ ERROR: SUPABASE_DB_URL no está definida.")
        sys.exit(1)

    errores = []
    conn = psycopg2.connect(SUPABASE_DB_URL)
    try:
        with conn.cursor() as cur:
            # 1. Fecha más reciente y total de registros
            cur.execute("""
                SELECT MAX(fecha), COUNT(*), COUNT(DISTINCT producto)
                FROM public.sniim_precios;
            """)
            ultima_fecha, total_filas, total_cultivos = cur.fetchone()

            if not ultima_fecha:
                print("❌ ERROR: La tabla public.sniim_precios está vacía.")
                sys.exit(1)

            hoy = dt.date.today()
            dias_atraso = (hoy - ultima_fecha).days

            # 2. Registros y cultivos en la última fecha
            cur.execute("""
                SELECT COUNT(*), COUNT(DISTINCT producto)
                FROM public.sniim_precios
                WHERE fecha = %s;
            """, (ultima_fecha,))
            filas_hoy, cultivos_hoy = cur.fetchone()

            # 3. Precios inválidos o extremos en los últimos 7 días
            cur.execute("""
                SELECT
                    COUNT(*) FILTER (WHERE precio_promedio IS NULL OR precio_promedio <= 0),
                    COUNT(*) FILTER (WHERE precio_promedio > %s)
                FROM public.sniim_precios
                WHERE fecha >= %s - INTERVAL '7 days';
            """, (PRECIO_MAX_RAZONABLE, ultima_fecha))
            precios_invalidos, precios_extremos = cur.fetchone()

        print("================ VALIDACIÓN SNIIM SUPABASE ================")
        print(f"Última fecha registrada: {ultima_fecha} (hace {dias_atraso} día(s))")
        print(f"Total acumulado:         {total_filas:,} filas | {total_cultivos} cultivos")
        print(f"Última fecha detalle:    {filas_hoy:,} filas | {cultivos_hoy} cultivos")
        print(f"Precios <= 0 o NULL:     {precios_invalidos}")
        print(f"Precios > ${PRECIO_MAX_RAZONABLE:,.0f}:       {precios_extremos}")
        print("===========================================================")

        if dias_atraso > MAX_DIAS_ATRASO:
            errores.append(f"Datos desactualizados: última fecha {ultima_fecha} (hace {dias_atraso} días, máximo permitido {MAX_DIAS_ATRASO}).")
        if filas_hoy < MIN_FILAS_ULTIMA_FECHA:
            errores.append(f"Volumen bajo en {ultima_fecha}: solo {filas_hoy} registros (mínimo esperado {MIN_FILAS_ULTIMA_FECHA}).")
        if precios_invalidos > 0:
            errores.append(f"Se detectaron {precios_invalidos} registros con precio NULL o <= 0 en los últimos 7 días.")
        if precios_extremos > 0:
            errores.append(f"Se detectaron {precios_extremos} registros con precio superior a ${PRECIO_MAX_RAZONABLE:,.0f}.")

        if errores:
            print("\n❌ VALIDACIÓN FALLIDA:")
            for e in errores:
                print(f"  - {e}")
            sys.exit(1)

        print("\n✅ VALIDACIÓN EXITOSA: Fechas y precios actualizados correctamente.")
    finally:
        conn.close()

if __name__ == "__main__":
    main()

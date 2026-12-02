-- =====================================================================
-- Sistema de Votacion Electronica Segura - ESINTEC
-- Script completo de la base de datos (MySQL 8 / MariaDB 10.10 o mas nuevo)
--
-- Se corre una sola vez como administrador de MySQL:
--     sudo mariadb < esquema.sql
-- Se puede volver a correr: no borra datos ni cambia las claves de cifrado.
--
-- Contenido (en el orden que pide la guia del proyecto):
--   1. Creacion de las bases de datos
--   2. Tablas y restricciones
--   3. Funciones y procedimientos almacenados
--   4. Vistas
--   5. Triggers de auditoria y proteccion
--   6. Usuarios y roles
--
-- Reglas que sigue todo el diseño:
--   - Ninguna tabla une al votante con su voto. "votos" solo se relaciona
--     con "elecciones", y quien ya voto se controla en "participaciones".
--   - Los votos no usan AUTO_INCREMENT ni guardan fecha, para que el orden
--     no permita adivinar quien voto por quien.
--   - DUI, correo y voto se cifran con AES_ENCRYPT. La clave vive en otra
--     base (votacion_claves) a la que ningun usuario de la aplicacion tiene
--     acceso; solo los procedimientos y vistas autorizados la usan.
-- =====================================================================


-- =====================================================================
-- 1. BASES DE DATOS
-- =====================================================================

CREATE DATABASE IF NOT EXISTS sistema_votacion
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- Base aparte solo para las claves de cifrado.
-- Ni el administrador, ni el operador, ni el auditor tienen permisos aqui.
CREATE DATABASE IF NOT EXISTS votacion_claves
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS votacion_claves.claves (
    nombre  VARCHAR(20) NOT NULL PRIMARY KEY,
    valor   VARBINARY(32) NOT NULL
) ENGINE = InnoDB;

-- Las claves se generan al azar dentro del servidor y nunca se muestran.
-- INSERT IGNORE: si ya existen no se cambian (si cambiaran, los datos
-- cifrados ya no se podrian leer).
--   datos  -> clave AES para DUI, correo y voto
--   indice -> clave para la huella del DUI (permite buscar sin descifrar)
INSERT IGNORE INTO votacion_claves.claves (nombre, valor) VALUES ('datos', RANDOM_BYTES(32));
INSERT IGNORE INTO votacion_claves.claves (nombre, valor) VALUES ('indice', RANDOM_BYTES(32));

USE sistema_votacion;


-- =====================================================================
-- 2. TABLAS Y RESTRICCIONES
-- =====================================================================

-- ---------- elecciones (Modulo 3: proceso electoral) ----------
CREATE TABLE IF NOT EXISTS elecciones (
    id_eleccion    INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    nombre         VARCHAR(100) NOT NULL,
    fecha_inicio   DATETIME NOT NULL,
    fecha_cierre   DATETIME NOT NULL,
    estado         ENUM('Activo', 'Finalizado') NOT NULL DEFAULT 'Activo',
    -- huella de la clave publica RSA con que la aplicacion cifra los votos
    huella_clave   CHAR(16) CHARACTER SET ascii NOT NULL,
    CONSTRAINT elecciones_nombre_unico UNIQUE (nombre),
    CONSTRAINT elecciones_fechas CHECK (fecha_cierre > fecha_inicio)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;


-- ---------- candidatos (Modulo 2) ----------
CREATE TABLE IF NOT EXISTS candidatos (
    id_candidato  INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    id_eleccion   INT UNSIGNED NOT NULL,
    nombre        VARCHAR(100) NOT NULL,
    cargo         VARCHAR(100) NOT NULL,
    partido       VARCHAR(100) NOT NULL,
    fotografia    VARCHAR(255) NULL,          -- ruta o URL
    CONSTRAINT candidatos_eleccion_fk FOREIGN KEY (id_eleccion)
        REFERENCES elecciones (id_eleccion) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT candidatos_unico UNIQUE (id_eleccion, nombre)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;


-- ---------- votantes (Modulo 1) ----------
-- dui_cifrado y correo_cifrado: AES_ENCRYPT con la clave "datos".
-- huella_dui: SHA-256 del DUI mezclado con la clave "indice". Sirve para
-- buscar al votante y para que no se registre dos veces, sin descifrar.
CREATE TABLE IF NOT EXISTS votantes (
    id_votante      INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    huella_dui      CHAR(64) CHARACTER SET ascii NOT NULL,
    dui_cifrado     VARBINARY(64) NOT NULL,
    nombre          VARCHAR(60) NOT NULL,
    apellido        VARCHAR(60) NOT NULL,
    carrera         VARCHAR(100) NOT NULL,
    correo_cifrado  VARBINARY(320) NOT NULL,
    fecha_registro  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT votantes_huella_unica UNIQUE (huella_dui)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;


-- ---------- participaciones ----------
-- Quien ya voto en cada eleccion. La llave primaria compuesta impide
-- el voto duplicado. A proposito NO tiene fecha ni enlace al voto.
CREATE TABLE IF NOT EXISTS participaciones (
    id_votante   INT UNSIGNED NOT NULL,
    id_eleccion  INT UNSIGNED NOT NULL,
    PRIMARY KEY (id_votante, id_eleccion),
    CONSTRAINT participaciones_votante_fk FOREIGN KEY (id_votante)
        REFERENCES votantes (id_votante) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT participaciones_eleccion_fk FOREIGN KEY (id_eleccion)
        REFERENCES elecciones (id_eleccion) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB;


-- ---------- votos (Modulo 4) ----------
-- Cifrado por capas:
--   capa 1 (aplicacion): nonce, voto_cifrado y clave_envuelta = RSA-OAEP + AES-GCM.
--          Solo se abre con la clave privada RSA del tribunal.
--   capa 2 (MySQL):      voto_bd = AES_ENCRYPT del id del candidato.
--          Solo la usa la vista v_resultados, y solo con la eleccion finalizada.
-- id_voto es un codigo al azar de 128 bits (el numero de papeleta). InnoDB
-- ordena las filas por la llave primaria, asi el orden fisico es aleatorio.
CREATE TABLE IF NOT EXISTS votos (
    id_voto         CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
    id_eleccion     INT UNSIGNED NOT NULL,
    nonce           VARCHAR(32) CHARACTER SET ascii NOT NULL,
    voto_cifrado    VARCHAR(1024) CHARACTER SET ascii NOT NULL,
    clave_envuelta  VARCHAR(1024) CHARACTER SET ascii NOT NULL,
    voto_bd         VARBINARY(64) NOT NULL,
    hash            CHAR(64) CHARACTER SET ascii NOT NULL,
    firma           VARCHAR(256) CHARACTER SET ascii NOT NULL,
    CONSTRAINT votos_eleccion_fk FOREIGN KEY (id_eleccion)
        REFERENCES elecciones (id_eleccion) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT votos_codigo_hex CHECK (id_voto REGEXP '^[0-9a-f]{32}$')
) ENGINE = InnoDB;


-- ---------- usuarios ----------
-- Personal que entra a la parte administrativa de la aplicacion.
-- La contraseña no se guarda: solo el resultado de scrypt con su sal.
CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario       INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    usuario          VARCHAR(50) NOT NULL,
    nombre_completo  VARCHAR(120) NOT NULL,
    rol              ENUM('administrador', 'operador', 'auditor') NOT NULL,
    sal              CHAR(32) CHARACTER SET ascii NOT NULL,
    hash_contrasena  CHAR(128) CHARACTER SET ascii NOT NULL,
    activo           BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT usuarios_usuario_unico UNIQUE (usuario)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;


-- ---------- auditoria ----------
-- InnoDB, igual que las demas. Antes era MyISAM para que un intento
-- bloqueado por un trigger quedara registrado aunque MySQL deshiciera la
-- sentencia, pero MySQL con GTID activado no deja escribir en MyISAM desde
-- un trigger ni desde una transaccion, y entonces fallaba todo. Los votos
-- y registros rechazados si quedan, porque los procedimientos los anotan
-- despues del ROLLBACK y la aplicacion trabaja con autocommit. Los intentos
-- de modificacion tambien quedan: ver la nota de la seccion 5 (triggers).
-- "usuario" guarda USER(): la cuenta que se conecto, no la del trigger.
CREATE TABLE IF NOT EXISTS auditoria (
    id_auditoria  INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    usuario       VARCHAR(100) NOT NULL,
    accion        VARCHAR(100) NOT NULL,
    tabla         VARCHAR(50) NOT NULL,
    detalle       VARCHAR(255) NULL,
    fecha         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;


-- =====================================================================
-- 3. FUNCIONES Y PROCEDIMIENTOS ALMACENADOS
-- =====================================================================
-- Todos usan SQL SECURITY DEFINER: corren con los permisos de quien
-- ejecuto este script, por eso pueden leer votacion_claves aunque el
-- usuario que los llama no pueda.

DELIMITER //

-- Revisa el formato 00000000-0 y el digito verificador del DUI:
-- los 8 primeros digitos por 9, 8, ..., 2; verificador = 10 - (suma mod 10).
DROP FUNCTION IF EXISTS fn_dui_valido //
CREATE FUNCTION fn_dui_valido(p_dui VARCHAR(20))
RETURNS BOOLEAN
DETERMINISTIC NO SQL
BEGIN
    DECLARE v_numeros CHAR(9);
    DECLARE v_suma INT DEFAULT 0;
    DECLARE v_i INT DEFAULT 1;
    DECLARE v_verificador INT;

    IF p_dui IS NULL OR p_dui NOT REGEXP '^[0-9]{8}-?[0-9]$' THEN
        RETURN FALSE;
    END IF;

    SET v_numeros = REPLACE(p_dui, '-', '');
    WHILE v_i <= 8 DO
        SET v_suma = v_suma + CAST(SUBSTRING(v_numeros, v_i, 1) AS UNSIGNED) * (10 - v_i);
        SET v_i = v_i + 1;
    END WHILE;

    SET v_verificador = (10 - (v_suma MOD 10)) MOD 10;
    RETURN v_verificador = CAST(SUBSTRING(v_numeros, 9, 1) AS UNSIGNED);
END //


-- Registra un votante con DUI y correo cifrados.
DROP PROCEDURE IF EXISTS sp_registrar_votante //
CREATE PROCEDURE sp_registrar_votante(
    IN p_dui      VARCHAR(20),
    IN p_nombre   VARCHAR(60),
    IN p_apellido VARCHAR(60),
    IN p_carrera  VARCHAR(100),
    IN p_correo   VARCHAR(254)
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_dui CHAR(10);
    DECLARE v_clave VARBINARY(32);
    DECLARE v_indice VARBINARY(32);
    DECLARE v_mensaje VARCHAR(255);

    -- si el registro se rechaza, queda en la auditoria con el motivo
    -- (sin el DUI ni el correo) y el error sigue hacia la aplicacion
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        GET DIAGNOSTICS CONDITION 1 v_mensaje = MESSAGE_TEXT;
        INSERT INTO auditoria (usuario, accion, tabla, detalle)
        VALUES (USER(), 'Registro de votante rechazado', 'votantes', LEFT(v_mensaje, 255));
        RESIGNAL;
    END;

    IF NOT fn_dui_valido(p_dui) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El DUI no es válido.';
    END IF;
    IF p_correo NOT REGEXP '^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El correo no es válido.';
    END IF;

    -- siempre se guarda con guion, asi "012345678" y "01234567-8" son el mismo
    SET v_dui = CONCAT(LEFT(REPLACE(p_dui, '-', ''), 8), '-', RIGHT(p_dui, 1));
    SELECT valor INTO v_clave FROM votacion_claves.claves WHERE nombre = 'datos';
    SELECT valor INTO v_indice FROM votacion_claves.claves WHERE nombre = 'indice';

    IF EXISTS (SELECT 1 FROM votantes WHERE huella_dui = SHA2(CONCAT(HEX(v_indice), v_dui), 256)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este DUI ya está registrado.';
    END IF;

    INSERT INTO votantes (huella_dui, dui_cifrado, nombre, apellido, carrera, correo_cifrado)
    VALUES (
        SHA2(CONCAT(HEX(v_indice), v_dui), 256),
        AES_ENCRYPT(v_dui, v_clave),
        TRIM(p_nombre), TRIM(p_apellido), TRIM(p_carrera),
        AES_ENCRYPT(LOWER(TRIM(p_correo)), v_clave)
    );
END //


-- Emite un voto. La aplicacion ya cifro el voto (capa 1); aqui se valida
-- todo, se agrega la capa 2 y se guarda en una sola transaccion.
-- El votante se autentica con su DUI registrado.
DROP PROCEDURE IF EXISTS sp_emitir_voto //
CREATE PROCEDURE sp_emitir_voto(
    IN p_dui             VARCHAR(20),
    IN p_id_eleccion     INT UNSIGNED,
    IN p_id_candidato    INT UNSIGNED,
    IN p_id_voto         CHAR(32),
    IN p_nonce           VARCHAR(32),
    IN p_voto_cifrado    VARCHAR(1024),
    IN p_clave_envuelta  VARCHAR(1024),
    IN p_hash            CHAR(64),
    IN p_firma           VARCHAR(256)
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_dui CHAR(10);
    DECLARE v_clave VARBINARY(32);
    DECLARE v_indice VARBINARY(32);
    DECLARE v_estado VARCHAR(20);
    DECLARE v_inicio DATETIME;
    DECLARE v_cierre DATETIME;
    DECLARE v_id_votante INT UNSIGNED;
    DECLARE v_mensaje VARCHAR(255);

    -- si algo falla, se deshace todo (no queda participacion sin voto).
    -- El intento rechazado queda en la auditoria con el motivo, pero sin
    -- el DUI. Se anota despues del ROLLBACK, asi el ROLLBACK no lo borra
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        GET DIAGNOSTICS CONDITION 1 v_mensaje = MESSAGE_TEXT;
        ROLLBACK;
        INSERT INTO auditoria (usuario, accion, tabla, detalle)
        VALUES (USER(), 'Voto rechazado', 'votos',
                LEFT(CONCAT('id_eleccion ', IFNULL(p_id_eleccion, '?'), ': ', v_mensaje), 255));
        RESIGNAL;
    END;

    IF NOT fn_dui_valido(p_dui) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El DUI no es válido.';
    END IF;

    SET v_dui = CONCAT(LEFT(REPLACE(p_dui, '-', ''), 8), '-', RIGHT(p_dui, 1));
    SELECT valor INTO v_clave FROM votacion_claves.claves WHERE nombre = 'datos';
    SELECT valor INTO v_indice FROM votacion_claves.claves WHERE nombre = 'indice';

    START TRANSACTION;

    -- FOR UPDATE bloquea la eleccion hasta el COMMIT: los votos de una
    -- misma eleccion se procesan de uno en uno, y el cierre espera.
    SELECT estado, fecha_inicio, fecha_cierre INTO v_estado, v_inicio, v_cierre
    FROM elecciones WHERE id_eleccion = p_id_eleccion FOR UPDATE;

    IF v_estado IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La elección no existe.';
    END IF;
    IF v_estado <> 'Activo' OR NOW() < v_inicio OR NOW() > v_cierre THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La votación no está abierta.';
    END IF;

    SELECT id_votante INTO v_id_votante FROM votantes
    WHERE huella_dui = SHA2(CONCAT(HEX(v_indice), v_dui), 256);
    IF v_id_votante IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este DUI no está registrado como votante.';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM candidatos
                   WHERE id_candidato = p_id_candidato AND id_eleccion = p_id_eleccion) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Ese candidato no participa en esta elección.';
    END IF;

    IF EXISTS (SELECT 1 FROM participaciones
               WHERE id_votante = v_id_votante AND id_eleccion = p_id_eleccion) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este DUI ya votó. No se puede votar dos veces.';
    END IF;

    -- primero la participacion y despues el voto (el trigger de votos lo revisa)
    INSERT INTO participaciones (id_votante, id_eleccion) VALUES (v_id_votante, p_id_eleccion);

    -- capa 2: el id del candidato (6 digitos) + 10 caracteres al azar llenan
    -- el primer bloque de 16 bytes de AES. Asi dos votos por el mismo
    -- candidato nunca dan el mismo cifrado.
    INSERT INTO votos (id_voto, id_eleccion, nonce, voto_cifrado, clave_envuelta, voto_bd, hash, firma)
    VALUES (
        p_id_voto, p_id_eleccion, p_nonce, p_voto_cifrado, p_clave_envuelta,
        AES_ENCRYPT(CONCAT(LPAD(p_id_candidato, 6, '0'), HEX(RANDOM_BYTES(5))), v_clave),
        p_hash, p_firma
    );

    COMMIT;
END //


-- Crea un proceso electoral nuevo.
DROP PROCEDURE IF EXISTS sp_crear_eleccion //
CREATE PROCEDURE sp_crear_eleccion(
    IN p_nombre        VARCHAR(100),
    IN p_fecha_inicio  DATETIME,
    IN p_fecha_cierre  DATETIME,
    IN p_huella_clave  CHAR(16)
)
SQL SECURITY DEFINER
BEGIN
    INSERT INTO elecciones (nombre, fecha_inicio, fecha_cierre, estado, huella_clave)
    VALUES (p_nombre, p_fecha_inicio, p_fecha_cierre, 'Activo', p_huella_clave);
    SELECT LAST_INSERT_ID() AS id_eleccion;
END //


-- Finaliza una eleccion. Si se cierra antes de lo previsto,
-- la fecha de cierre pasa a ser la de este momento.
DROP PROCEDURE IF EXISTS sp_cerrar_eleccion //
CREATE PROCEDURE sp_cerrar_eleccion(IN p_id_eleccion INT UNSIGNED)
SQL SECURITY DEFINER
BEGIN
    UPDATE elecciones
    SET estado = 'Finalizado', fecha_cierre = LEAST(fecha_cierre, NOW())
    WHERE id_eleccion = p_id_eleccion AND estado = 'Activo';

    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La elección no existe o ya estaba finalizada.';
    END IF;
END //


-- Muestra los votantes con DUI y correo descifrados.
-- Solo lo puede ejecutar el rol administrador.
DROP PROCEDURE IF EXISTS sp_ver_votantes //
CREATE PROCEDURE sp_ver_votantes()
SQL SECURITY DEFINER
BEGIN
    DECLARE v_clave VARBINARY(32);
    SELECT valor INTO v_clave FROM votacion_claves.claves WHERE nombre = 'datos';

    INSERT INTO auditoria (usuario, accion, tabla, detalle)
    VALUES (USER(), 'Consulta de datos descifrados', 'votantes', NULL);

    SELECT id_votante,
           CAST(AES_DECRYPT(dui_cifrado, v_clave) AS CHAR(10)) AS dui,
           nombre, apellido, carrera,
           CAST(AES_DECRYPT(correo_cifrado, v_clave) AS CHAR(254)) AS correo,
           fecha_registro
    FROM votantes
    ORDER BY apellido, nombre;
END //

DELIMITER ;


-- =====================================================================
-- 4. VISTAS
-- =====================================================================

-- Votantes sin datos sensibles: DUI y correo se ven como bytes cifrados.
-- Sirve de evidencia de que los datos estan cifrados en la tabla.
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_votantes AS
SELECT id_votante,
       nombre,
       apellido,
       carrera,
       HEX(dui_cifrado)    AS dui_cifrado,
       HEX(correo_cifrado) AS correo_cifrado,
       fecha_registro
FROM votantes;


-- Candidatos con los datos de su eleccion.
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_candidatos AS
SELECT c.id_candidato,
       c.nombre,
       c.cargo,
       c.partido,
       c.fotografia,
       e.id_eleccion,
       e.nombre AS eleccion,
       e.estado
FROM candidatos c
JOIN elecciones e ON e.id_eleccion = c.id_eleccion;


-- Participacion por eleccion y control de cuadre:
-- quienes votaron (participaciones) contra votos en la urna.
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_participacion AS
SELECT e.id_eleccion,
       e.nombre AS eleccion,
       e.estado,
       t.registrados,
       COALESCE(p.participaron, 0) AS participaron,
       COALESCE(v.votos_en_urna, 0) AS votos_en_urna,
       ROUND(100 * COALESCE(p.participaron, 0) / NULLIF(t.registrados, 0), 2) AS porcentaje_participacion,
       COALESCE(p.participaron, 0) = COALESCE(v.votos_en_urna, 0) AS cuadra
FROM elecciones e
CROSS JOIN (SELECT COUNT(*) AS registrados FROM votantes) t
LEFT JOIN (SELECT id_eleccion, COUNT(*) AS participaron
           FROM participaciones GROUP BY id_eleccion) p ON p.id_eleccion = e.id_eleccion
LEFT JOIN (SELECT id_eleccion, COUNT(*) AS votos_en_urna
           FROM votos GROUP BY id_eleccion) v ON v.id_eleccion = e.id_eleccion;


-- Resultados: descifra la capa 2 del voto y cuenta por candidato.
-- Solo muestra elecciones finalizadas y solo totales, nunca votos sueltos.
-- Por eso la puede leer cualquier rol con SELECT sin conocer la clave.
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_resultados AS
SELECT e.id_eleccion,
       e.nombre AS eleccion,
       c.id_candidato,
       c.nombre AS candidato,
       c.cargo,
       c.partido,
       COUNT(v.id_voto) AS votos,
       ROUND(100 * COUNT(v.id_voto)
             / NULLIF(SUM(COUNT(v.id_voto)) OVER (PARTITION BY e.id_eleccion), 0), 2) AS porcentaje,
       RANK() OVER (PARTITION BY e.id_eleccion ORDER BY COUNT(v.id_voto) DESC) AS posicion
FROM elecciones e
JOIN candidatos c ON c.id_eleccion = e.id_eleccion
LEFT JOIN votos v
       ON v.id_eleccion = e.id_eleccion
      AND CAST(LEFT(CAST(AES_DECRYPT(v.voto_bd,
              (SELECT valor FROM votacion_claves.claves WHERE nombre = 'datos')) AS CHAR(16)), 6)
              AS UNSIGNED) = c.id_candidato
WHERE e.estado = 'Finalizado'
GROUP BY e.id_eleccion, e.nombre, c.id_candidato, c.nombre, c.cargo, c.partido;


-- Resumen de la auditoria: cuantas veces se hizo cada accion y por quien.
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_auditoria_resumen AS
SELECT accion,
       tabla,
       usuario,
       COUNT(*)   AS veces,
       MIN(fecha) AS primera_vez,
       MAX(fecha) AS ultima_vez
FROM auditoria
GROUP BY accion, tabla, usuario;


-- =====================================================================
-- 5. TRIGGERS
-- =====================================================================
-- Se usa USER() y no CURRENT_USER(): dentro de un trigger, CURRENT_USER()
-- devuelve el dueño del trigger, no la cuenta que hizo el cambio.
--
-- Como la auditoria es InnoDB, si un trigger anota algo y despues da un
-- error con SIGNAL, MySQL deshace la sentencia completa, y con ella lo que
-- se anoto: el intento se pierde. Por eso los intentos de MODIFICACION
-- (UPDATE) no dan error: el trigger anota el intento y vuelve a poner en
-- NEW los mismos valores de OLD. El UPDATE termina bien pero no cambia
-- nada (0 filas cambiadas), y el registro de la auditoria se queda.
-- Esto no se puede hacer con un DELETE ni con un INSERT: esos se bloquean
-- con SIGNAL, y con InnoDB no quedan en la auditoria.

DELIMITER //

-- ---------- votantes ----------
DROP TRIGGER IF EXISTS trg_votantes_insertar //
CREATE TRIGGER trg_votantes_insertar
AFTER INSERT ON votantes
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (usuario, accion, tabla, detalle)
    VALUES (USER(), 'Inserción de votante', 'votantes', CONCAT('id_votante ', NEW.id_votante));
END //


-- ---------- votos ----------
-- Un voto solo entra si hay una participacion que todavia no tiene voto.
-- Asi nadie puede meter votos directo en la tabla saltandose sp_emitir_voto.
DROP TRIGGER IF EXISTS trg_votos_validar //
CREATE TRIGGER trg_votos_validar
BEFORE INSERT ON votos
FOR EACH ROW
BEGIN
    IF (SELECT COUNT(*) FROM votos WHERE id_eleccion = NEW.id_eleccion)
       >= (SELECT COUNT(*) FROM participaciones WHERE id_eleccion = NEW.id_eleccion) THEN
        INSERT INTO auditoria (usuario, accion, tabla, detalle)
        VALUES (USER(), 'Intento de voto sin participación', 'votos',
                CONCAT('id_eleccion ', NEW.id_eleccion));
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Voto rechazado: no corresponde a ningún votante.';
    END IF;
END //

-- No se guarda el id del voto ni el candidato, solo que hubo un voto.
DROP TRIGGER IF EXISTS trg_votos_insertar //
CREATE TRIGGER trg_votos_insertar
AFTER INSERT ON votos
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (usuario, accion, tabla, detalle)
    VALUES (USER(), 'Emisión de voto', 'votos', CONCAT('id_eleccion ', NEW.id_eleccion));
END //

-- el intento queda anotado y el voto se queda como estaba (ver la nota de arriba)
DROP TRIGGER IF EXISTS trg_votos_modificar //
CREATE TRIGGER trg_votos_modificar
BEFORE UPDATE ON votos
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (usuario, accion, tabla, detalle)
    VALUES (USER(), 'Intento de modificación de voto', 'votos', CONCAT('id_voto ', OLD.id_voto));
    SET NEW.id_voto = OLD.id_voto,
        NEW.id_eleccion = OLD.id_eleccion,
        NEW.nonce = OLD.nonce,
        NEW.voto_cifrado = OLD.voto_cifrado,
        NEW.clave_envuelta = OLD.clave_envuelta,
        NEW.voto_bd = OLD.voto_bd,
        NEW.hash = OLD.hash,
        NEW.firma = OLD.firma;
END //

DROP TRIGGER IF EXISTS trg_votos_eliminar //
CREATE TRIGGER trg_votos_eliminar
BEFORE DELETE ON votos
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (usuario, accion, tabla, detalle)
    VALUES (USER(), 'Intento de eliminación de voto', 'votos', CONCAT('id_voto ', OLD.id_voto));
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Los votos no se pueden eliminar.';
END //


-- ---------- participaciones ----------
-- Si se pudiera borrar o cambiar una participacion, el votante podria
-- volver a votar.
DROP TRIGGER IF EXISTS trg_participaciones_modificar //
CREATE TRIGGER trg_participaciones_modificar
BEFORE UPDATE ON participaciones
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (usuario, accion, tabla, detalle)
    VALUES (USER(), 'Intento de modificación de participación', 'participaciones',
            CONCAT('id_votante ', OLD.id_votante, ', id_eleccion ', OLD.id_eleccion));
    -- la participacion se queda como estaba
    SET NEW.id_votante = OLD.id_votante,
        NEW.id_eleccion = OLD.id_eleccion;
END //

DROP TRIGGER IF EXISTS trg_participaciones_eliminar //
CREATE TRIGGER trg_participaciones_eliminar
BEFORE DELETE ON participaciones
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (usuario, accion, tabla, detalle)
    VALUES (USER(), 'Intento de eliminación de participación', 'participaciones',
            CONCAT('id_votante ', OLD.id_votante, ', id_eleccion ', OLD.id_eleccion));
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Las participaciones no se pueden eliminar.';
END //


-- ---------- candidatos ----------
DROP TRIGGER IF EXISTS trg_candidatos_actualizar //
CREATE TRIGGER trg_candidatos_actualizar
AFTER UPDATE ON candidatos
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (usuario, accion, tabla, detalle)
    VALUES (USER(), 'Actualización de candidato', 'candidatos',
            LEFT(CONCAT('id_candidato ', OLD.id_candidato, ': ',
                        OLD.nombre, ' / ', OLD.cargo, ' / ', OLD.partido, ' -> ',
                        NEW.nombre, ' / ', NEW.cargo, ' / ', NEW.partido), 255));
END //


-- ---------- elecciones ----------
-- Una eleccion finalizada no se puede volver a abrir ni cambiar: el intento
-- queda anotado y la eleccion se queda como estaba.
DROP TRIGGER IF EXISTS trg_elecciones_modificar //
CREATE TRIGGER trg_elecciones_modificar
BEFORE UPDATE ON elecciones
FOR EACH ROW
BEGIN
    IF OLD.estado = 'Finalizado' THEN
        INSERT INTO auditoria (usuario, accion, tabla, detalle)
        VALUES (USER(), 'Intento de modificar elección finalizada', 'elecciones',
                CONCAT('id_eleccion ', OLD.id_eleccion));
        SET NEW.id_eleccion = OLD.id_eleccion,
            NEW.nombre = OLD.nombre,
            NEW.fecha_inicio = OLD.fecha_inicio,
            NEW.fecha_cierre = OLD.fecha_cierre,
            NEW.estado = OLD.estado,
            NEW.huella_clave = OLD.huella_clave;
    ELSEIF NEW.estado = 'Finalizado' THEN
        INSERT INTO auditoria (usuario, accion, tabla, detalle)
        VALUES (USER(), 'Cierre de elección', 'elecciones', CONCAT('id_eleccion ', OLD.id_eleccion));
    END IF;
END //


-- ---------- auditoria ----------
-- La bitacora no se puede alterar ni borrar, ni siquiera el administrador.
DROP TRIGGER IF EXISTS trg_auditoria_modificar //
CREATE TRIGGER trg_auditoria_modificar
BEFORE UPDATE ON auditoria
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La auditoría no se puede modificar.';
END //

DROP TRIGGER IF EXISTS trg_auditoria_eliminar //
CREATE TRIGGER trg_auditoria_eliminar
BEFORE DELETE ON auditoria
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La auditoría no se puede eliminar.';
END //

DELIMITER ;


-- =====================================================================
-- 6. USUARIOS Y ROLES
-- =====================================================================
-- Las contraseñas del administrador y del operador se cambian antes de
-- correr el script. La del auditor es la que indica la guia del proyecto.

CREATE ROLE IF NOT EXISTS administrador;
CREATE ROLE IF NOT EXISTS operador;
CREATE ROLE IF NOT EXISTS auditor;

-- Administrador: permisos completos sobre la base de datos.
GRANT ALL PRIVILEGES ON sistema_votacion.* TO administrador;

-- Operador electoral: SELECT, INSERT y UPDATE. No puede eliminar registros.
-- Ademas puede ejecutar solo los procedimientos del proceso electoral
-- (registrar votantes, emitir votos, crear y cerrar elecciones).
-- No puede ejecutar sp_ver_votantes, que muestra datos descifrados.
GRANT SELECT, INSERT, UPDATE ON sistema_votacion.* TO operador;
GRANT EXECUTE ON PROCEDURE sistema_votacion.sp_registrar_votante TO operador;
GRANT EXECUTE ON PROCEDURE sistema_votacion.sp_emitir_voto TO operador;
GRANT EXECUTE ON PROCEDURE sistema_votacion.sp_crear_eleccion TO operador;
GRANT EXECUTE ON PROCEDURE sistema_votacion.sp_cerrar_eleccion TO operador;

-- Auditor: solo lectura.
GRANT SELECT ON sistema_votacion.* TO auditor;

CREATE USER IF NOT EXISTS 'admin_votacion'@'localhost' IDENTIFIED BY 'CAMBIAR_CONTRASENA_ADMIN';
CREATE USER IF NOT EXISTS 'operador'@'localhost' IDENTIFIED BY 'CAMBIAR_CONTRASENA_OPERADOR';
CREATE USER IF NOT EXISTS 'auditor'@'localhost' IDENTIFIED BY 'Auditor2027!';

-- Asignacion de roles a usuarios
GRANT administrador TO 'admin_votacion'@'localhost';
GRANT operador TO 'operador'@'localhost';
GRANT auditor TO 'auditor'@'localhost';

-- El rol se activa solo al iniciar sesion.
-- MariaDB:
SET DEFAULT ROLE administrador FOR 'admin_votacion'@'localhost';
SET DEFAULT ROLE operador FOR 'operador'@'localhost';
SET DEFAULT ROLE auditor FOR 'auditor'@'localhost';
-- En MySQL 8 estas tres lineas se escriben con TO en lugar de FOR:
--   SET DEFAULT ROLE administrador TO 'admin_votacion'@'localhost';

FLUSH PRIVILEGES;

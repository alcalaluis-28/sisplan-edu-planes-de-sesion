-- Base de datos SISPLAN EDU
-- Estructura relacional igual al modelo relacional original (personas, docentes, administrativos,
-- grados, grupos, cursos, contenidos, plansesion), más dos tablas nuevas que no modifican
-- ninguna tabla original: credenciales (login) y revisiones (observaciones de dirección).

-- Fuerza la codificación de esta conexión a UTF-8: sin esto, el cliente que
-- ejecuta este script (según su configuración por defecto) puede guardar los
-- nombres con tildes y eñes de forma corrupta (por ejemplo "Alcalá" quedando
-- como "AlcalÃ¡"), aunque el archivo en sí esté bien codificado.
SET NAMES utf8mb4;

CREATE DATABASE IF NOT EXISTS sisplan_edu
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE sisplan_edu;

CREATE TABLE personas (
    idpersona       INT PRIMARY KEY AUTO_INCREMENT,
    apellidos       VARCHAR(100) NOT NULL,
    nombres         VARCHAR(100) NOT NULL,
    dni             VARCHAR(8) UNIQUE,
    correo          VARCHAR(100),
    telefono        VARCHAR(20),
    fechanacimiento DATE
);

CREATE TABLE docentes (
    iddocente          INT PRIMARY KEY AUTO_INCREMENT,
    idpersona          INT NOT NULL,
    tipocontrato       VARCHAR(50),
    tiposervicio       VARCHAR(50),
    correoinstitucional VARCHAR(100),
    FOREIGN KEY (idpersona) REFERENCES personas(idpersona)
);

CREATE TABLE administrativos (
    idadministrativo INT PRIMARY KEY AUTO_INCREMENT,
    idpersona         INT NOT NULL,
    FOREIGN KEY (idpersona) REFERENCES personas(idpersona)
);

CREATE TABLE grados (
    idgrado INT PRIMARY KEY AUTO_INCREMENT,
    grado   VARCHAR(20),
    anio    VARCHAR(10)
);

CREATE TABLE grupos (
    idgrupo    INT PRIMARY KEY AUTO_INCREMENT,
    iddocente  INT NOT NULL,
    idgrado    INT NOT NULL,
    seccion    VARCHAR(5),
    FOREIGN KEY (iddocente) REFERENCES docentes(iddocente),
    FOREIGN KEY (idgrado) REFERENCES grados(idgrado)
);

CREATE TABLE cursos (
    idcurso      INT PRIMARY KEY AUTO_INCREMENT,
    nombrecurso  VARCHAR(100)
);

CREATE TABLE contenidos (
    idcontenido INT PRIMARY KEY AUTO_INCREMENT,
    idgrado     INT NOT NULL,
    idcurso     INT NOT NULL,
    FOREIGN KEY (idgrado) REFERENCES grados(idgrado),
    FOREIGN KEY (idcurso) REFERENCES cursos(idcurso)
);

CREATE TABLE plansesion (
    idplan            INT PRIMARY KEY AUTO_INCREMENT,
    idcontenido       INT NOT NULL,
    fechasesion       DATETIME,
    fechacreacion     DATETIME,
    fechavalidacion   DATETIME,
    sesionjson        JSON,
    idadministrativo  INT NOT NULL,
    mongo_id          VARCHAR(50),
    FOREIGN KEY (idcontenido) REFERENCES contenidos(idcontenido),
    FOREIGN KEY (idadministrativo) REFERENCES administrativos(idadministrativo)
);

-- Tabla nueva: credenciales de acceso (no modifica ninguna tabla del modelo original)
CREATE TABLE credenciales (
    idcredencial INT PRIMARY KEY AUTO_INCREMENT,
    idpersona    INT NOT NULL,
    usuario      VARCHAR(50) NOT NULL UNIQUE,
    clave_hash   VARCHAR(255) NOT NULL,
    rol          ENUM('docente', 'direccion') NOT NULL,
    estado       ENUM('activo', 'inactivo') DEFAULT 'activo',
    auth_version INT NOT NULL DEFAULT 1,
    FOREIGN KEY (idpersona) REFERENCES personas(idpersona)
);

CREATE TABLE intentos_login (
    clave CHAR(64) PRIMARY KEY,
    intentos SMALLINT NOT NULL DEFAULT 0,
    ventana_inicio DATETIME NOT NULL,
    bloqueado_hasta DATETIME NULL
);

-- Tabla nueva: observaciones registradas por dirección sobre una sesión
CREATE TABLE revisiones (
    idrevision       INT PRIMARY KEY AUTO_INCREMENT,
    idplan           INT NOT NULL,
    idadministrativo INT NOT NULL,
    comentario       TEXT NOT NULL,
    fecharevision    DATETIME NOT NULL,
    FOREIGN KEY (idplan) REFERENCES plansesion(idplan),
    FOREIGN KEY (idadministrativo) REFERENCES administrativos(idadministrativo)
);

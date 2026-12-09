-- The existing clinic application's own schema and some of its data.
-- Nothing here knows about openEHR. Times are local clinic time (Europe/Berlin), as the app writes them.

DROP DATABASE IF EXISTS Clinic;
GO
CREATE DATABASE Clinic;
GO
USE Clinic;
GO

CREATE TABLE dbo.Patients (
  PatientID  int IDENTITY PRIMARY KEY,
  MRN        varchar(20)   NOT NULL UNIQUE,
  FirstName  nvarchar(100) NOT NULL,
  LastName   nvarchar(100) NOT NULL,
  BirthDate  date          NOT NULL
);

CREATE TABLE dbo.Visits (
  VisitID      int IDENTITY PRIMARY KEY,
  PatientID    int           NOT NULL REFERENCES dbo.Patients (PatientID),
  VisitStart   datetime2(0)  NOT NULL,
  VisitEnd     datetime2(0)  NULL,
  ProviderName nvarchar(100) NOT NULL
);

-- One row per set of vital signs. BPPosition is a one-letter code from the app's drop-down:
-- S = sitting, T = standing, L = lying, ? = not recorded.
CREATE TABLE dbo.Vitals (
  VitalID    int IDENTITY PRIMARY KEY,
  VisitID    int           NOT NULL REFERENCES dbo.Visits (VisitID),
  TakenAt    datetime2(0)  NOT NULL,
  BPSys      smallint      NULL,
  BPDia      smallint      NULL,
  BPPosition char(1)       NULL,
  PulseRate  smallint      NULL,
  TempC      decimal(4, 1) NULL,
  Notes      nvarchar(max) NULL
);
GO

INSERT INTO dbo.Patients (MRN, FirstName, LastName, BirthDate) VALUES
  ('MRN-1001', N'Jonas', N'Weber', '1961-07-14'),
  ('MRN-1002', N'Amira', N'Haddad', '1978-02-03');

INSERT INTO dbo.Visits (PatientID, VisitStart, VisitEnd, ProviderName) VALUES
  (1, '2026-03-02 09:00', '2026-03-02 09:20', N'Dr. Petra Lang'),
  (1, '2026-04-06 09:30', '2026-04-06 09:45', N'Dr. Petra Lang'),
  (2, '2026-03-03 14:00', NULL,               N'Dr. Omar Said'),
  (2, '2026-03-10 11:00', NULL,               N'Dr. Omar Said');   -- a visit without vital signs

INSERT INTO dbo.Vitals (VisitID, TakenAt, BPSys, BPDia, BPPosition, PulseRate, TempC, Notes) VALUES
  (1, '2026-03-02 09:05', 152, 94, 'S', 78, 36.7, NULL),
  (1, '2026-03-02 09:12', 146, 92, 'S', 74, NULL, N'Repeated after rest'),
  (2, '2026-04-06 09:35', 138, 86, 'T', 72, NULL, NULL),
  (3, '2026-03-03 14:05', 118, 76, '?', 66, 37.1, NULL),
  (3, '2026-03-03 14:10', NULL, NULL, NULL, 64, NULL, N'Pulse only');
GO

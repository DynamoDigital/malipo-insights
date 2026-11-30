-- Malipo GenAI schema — matches the EF Core MySql migration exactly.
-- Runs automatically when the MariaDB container first starts.

CREATE DATABASE IF NOT EXISTS malipo CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE malipo;

CREATE TABLE Checkouts (
  Id          char(36)  NOT NULL,
  CheckoutData longtext NOT NULL,
  PRIMARY KEY (Id)
);

CREATE TABLE Clusters (
  Id          char(36) NOT NULL,
  ClusterCode int      NOT NULL AUTO_INCREMENT,
  IsActive    tinyint(1) NOT NULL,
  PRIMARY KEY (Id),
  UNIQUE KEY IX_Clusters_ClusterCode (ClusterCode)
);

CREATE TABLE ClusterItems (
  Id              char(36)     NOT NULL,
  CheckoutDate    datetime(6)  NOT NULL,
  CheckoutId      char(36)     NOT NULL,
  ClusterId       char(36)     NOT NULL,
  ClusterItemCode int          NOT NULL,
  ClusteredAt     datetime(6)  NOT NULL,
  Name            longtext     NOT NULL,
  UnitPrice       double       NOT NULL,
  PRIMARY KEY (Id),
  UNIQUE KEY IX_ClusterItems_ClusterItemCode (ClusterItemCode),
  KEY IX_ClusterItems_CheckoutId (CheckoutId),
  KEY IX_ClusterItems_ClusterId (ClusterId),
  CONSTRAINT FK_ClusterItems_Checkouts FOREIGN KEY (CheckoutId)
    REFERENCES Checkouts (Id) ON DELETE CASCADE,
  CONSTRAINT FK_ClusterItems_Clusters  FOREIGN KEY (ClusterId)
    REFERENCES Clusters  (Id) ON DELETE CASCADE
);

-- ── Seed data (smoke-test rows) ─────────────────────────────────────────────
INSERT INTO Checkouts (Id, CheckoutData) VALUES
  ('aaaa0001-0000-0000-0000-000000000001',
   '{"merchant":"Shell Garage CBD","vatNumber":"ZA4120185038","vehicle":"GP123456"}'),
  ('aaaa0002-0000-0000-0000-000000000002',
   '{"merchant":"BP Express Rosebank","vatNumber":"ZA9876543210","vehicle":"GP654321"}');

INSERT INTO Clusters (Id, ClusterCode, IsActive) VALUES
  ('bbbb0001-0000-0000-0000-000000000001', 1, 1),
  ('bbbb0002-0000-0000-0000-000000000002', 2, 1);

INSERT INTO ClusterItems
  (Id, CheckoutDate, CheckoutId, ClusterId, ClusterItemCode, ClusteredAt, Name, UnitPrice)
VALUES
  ('cccc0001-0000-0000-0000-000000000001',
   '2024-11-01 08:30:00', 'aaaa0001-0000-0000-0000-000000000001',
   'bbbb0001-0000-0000-0000-000000000001', 1001,
   '2024-11-01 08:31:00', 'Unleaded 95 Fuel', 22.50),

  ('cccc0002-0000-0000-0000-000000000002',
   '2024-11-02 14:00:00', 'aaaa0001-0000-0000-0000-000000000001',
   'bbbb0001-0000-0000-0000-000000000001', 1002,
   '2024-11-02 14:01:00', 'Diesel 50ppm', 20.10),

  ('cccc0003-0000-0000-0000-000000000003',
   '2024-11-03 09:15:00', 'aaaa0002-0000-0000-0000-000000000002',
   'bbbb0002-0000-0000-0000-000000000002', 1003,
   '2024-11-03 09:16:00', 'Car Wash Premium', 85.00),

  ('cccc0004-0000-0000-0000-000000000004',
   '2024-11-04 11:45:00', 'aaaa0002-0000-0000-0000-000000000002',
   'bbbb0002-0000-0000-0000-000000000002', 1004,
   '2024-11-04 11:46:00', 'Windscreen Wiper Fluid', 45.99);

# Custom Ontop image: the stock image + the MariaDB JDBC driver baked in, so a
# fresh clone needs no manual jar download. The driver is fetched at build time and
# placed where Ontop scans for drivers (/opt/ontop/jdbc).
ARG MARIADB_JDBC_VERSION=3.5.3

FROM curlimages/curl:8.11.0 AS jar
ARG MARIADB_JDBC_VERSION
RUN curl -L --fail -o /tmp/mariadb.jar \
    "https://repo1.maven.org/maven2/org/mariadb/jdbc/mariadb-java-client/${MARIADB_JDBC_VERSION}/mariadb-java-client-${MARIADB_JDBC_VERSION}.jar"

FROM ontop/ontop:5.5.0
COPY --from=jar /tmp/mariadb.jar /opt/ontop/jdbc/mariadb-java-client.jar

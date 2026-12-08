FROM ontop/ontop:5.5.0

USER root

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/ontop/jdbc /opt/ontop/input \
    && wget -O /opt/ontop/jdbc/mariadb-java-client-3.5.3.jar \
        https://repo1.maven.org/maven2/org/mariadb/jdbc/mariadb-java-client/3.5.3/mariadb-java-client-3.5.3.jar

COPY ontology/malipo-insights.tbox.ttl /opt/ontop/input/malipo-insights.tbox.ttl
COPY ontology/mappings/malipo-r2rml.ttl /opt/ontop/input/malipo-r2rml.ttl
COPY deploy/entrypoint.sh /opt/ontop/malipo-entrypoint.sh

RUN chown -R ontop:ontop /opt/ontop/jdbc /opt/ontop/input /opt/ontop/malipo-entrypoint.sh \
    && chmod 755 /opt/ontop/malipo-entrypoint.sh

USER ontop

ENTRYPOINT ["/opt/ontop/malipo-entrypoint.sh"]

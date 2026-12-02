FROM apache/hop:2.20.0
USER root
RUN apk add --no-cache python3
USER hop
RUN /opt/hop/hop marketplace install org.apache.hop:hop-tech-mongodb:2.20.0

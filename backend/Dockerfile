FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /src
COPY . .
RUN mvn -B -ntp -DskipTests clean package
FROM eclipse-temurin:21-jre-jammy
RUN useradd -u 10001 --create-home api && mkdir /materials && chown api /materials
WORKDIR /app
COPY --from=build /src/rongedai-app/target/rongedai-app-*.jar app.jar
USER api
ENTRYPOINT ["java","-XX:MaxRAMPercentage=65","-jar","app.jar","--spring.profiles.active=prod"]

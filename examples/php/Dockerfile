FROM composer:2 AS composer

FROM php:8.4-cli-alpine
RUN apk add --no-cache --virtual .build $PHPIZE_DEPS && pecl install pcov && docker-php-ext-enable pcov && apk del .build
COPY --from=composer /usr/bin/composer /usr/bin/composer
WORKDIR /app

# Отчет по лабораторной работе №5: GitLab, Keycloak, nginx и раннеры

Суть лабы: поднять свою маленькую платформу для разработки, чтобы в GitLab и Grafana можно было зайти через один аккаунт, закрыть GitLab за nginx и прогнать свой сервис через два вида CI-раннеров. Плюс мониторинг, куда же без него.

## Часть 1. Запуск и единый вход

Сначала выяснилось, что Docker у меня ограничен четырьмя гигабайтами оперативки. Keycloak, Grafana и nginx спокойно завелись, но GitLab и локальный Kubernetes-кластер добавляли слишком много нагрузки. Для повторной попытки временно подняла лимит WSL2 до 8 ГБ (старую настройку сохранила) и перезапустила только Docker. В GitLab CE уменьшила число отдельных рабочих процессов Puma до 0 (это один процесс в single mode, а не отсутствие сервера), ограничила Sidekiq десятью потоками, отключила встроенный мониторинг и добавила настройки экономии памяти Gitaly и Rails. Это по инструкции GitLab для слабых машин. В рабочем состоянии сам GitLab занял около 2,4–2,5 ГБ по docker stats. Наконец-то контейнер стал healthy, а страница входа начала отвечать 200.

В Keycloak подготовила realm team и два OIDC клиента, gitlab и grafana. Realm — отдельное пространство пользователей, а client — приложение, которое доверяет Keycloak. Для каждого клиента свой секрет и собственный адрес возврата после авторизации. Один тестовый пользователь demo.

Сначала вход в Grafana через Keycloak работал, а в GitLab появилась ошибка SSL: GitLab пытался обратиться к HTTP-провайдеру по TLS. Поэтому настроила для самого Keycloak HTTPS на 8443, с отдельным самоподписанным сертификатом для sso.lab.test. В GitLab добавила init-контейнер, который копирует публичный сертификат в trusted-certs (прямое read-only монтирование не подошло, GitLab при reconfigure пытается поменять права файла). Grafana также доверяет этому сертификату. Проверка HTTPS-discovery из контейнера GitLab вернула 200, то есть дело уже не в доверии к сертификату.

В GitLab появилась кнопка Keycloak. При нажатии браузер перенаправляется на Keycloak из realm TEAM.

![GitLab CE, вход через Keycloak](screenshots/gitlab-keycloak-login.png)

![Форма Keycloak при входе в GitLab](screenshots/gitlab-keycloak-form.png)

После ввода логина и пароля Keycloak возвращает браузер обратно в GitLab с кодом. GitLab сам обменивает код на токены, проверяет их и создаёт сессию для этого пользователя. Проверила через API: вошла как demo, Demo User. На странице созданного проекта сам GitLab сообщает, что аккаунт аутентифицирован через SSO.

![Профиль Demo User в GitLab](screenshots/gitlab-sso-success.png)

![Локальный проект, аккаунт через SSO](screenshots/gitlab-project.png)

Затем в том же браузере открыла Grafana и нажала Sign in with Keycloak. Повторно логин и пароль вводить не пришлось: Keycloak уже знает пользователя по своей сессии. В Grafana поля профиля подтянулись через Generic OAuth, имя Demo User, почта demo@example.test.

![Вход в Grafana](screenshots/grafana-keycloak-login.png)

![Тот же пользователь в Grafana после перехода из GitLab](screenshots/grafana-same-session.png)

Пароли и ключи генерируются локально в prepare.py, в репозиторий не попадают.

## Часть 2. Nginx и доступ

Отдельный nginx стоит перед GitLab, сам GitLab наружу напрямую не опубликован. Внешний nginx принимает HTTPS с самоподписанным сертификатом, а внутри Docker-сети проксирует запрос к GitLab. При обращении на 80 порт получается редирект на 443. Для Docker DNS настроила resolver, чтобы nginx мог стартовать ещё до backend и корректно находить его после изменения IP контейнера.

Решила закрыть /admin и ограничить частоту запросов к /users/sign_in: 2 запроса в секунду, burst 3. Первое правило убирает доступ к административной зоне извне, второе снижает нагрузку от частых попыток входа. Ограничение относится к странице логина GitLab, а не к защите самого Keycloak.

Проверила сначала отдельно nginx: HTTP дал 301, /admin дал 403. До готовности GitLab запросы, прошедшие лимит, давали 502 (backend не был запущен). После того как сам GitLab заработал, повторила проверку уже с нормальным backend. Обычный HTTPS вход вернул 200, а из десяти параллельных запросов четыре получили 200 и шесть получили 429. То есть нормальный доступ сохранён, но слишком частые запросы отклоняются.

![Доступ к /admin запрещён](screenshots/nginx-admin-denied.png)

[Фактические HTTP-коды после запуска GitLab](screenshots/nginx-live-backend.txt).

## Часть 3. CI/CD: статический и динамический раннер

Написала маленький Python-сервис, который отдаёт JSON на /health, и добавила Dockerfile. В локальном GitLab создала приватный проект demo/ict-lab5-service. В .gitlab-ci.yml задачи разведены так:

- lint (тег static): проверка синтаксиса Python. Она короткая, нет смысла каждый раз ждать отдельного Kubernetes-пода.
- unit и smoke (тег dynamic): проверка функций сервиса и настоящий HTTP-запрос к запущенному сервису. Эти задачи независимы, поэтому идут параллельно в разных подах.
- publish (тег static): сборка образа через Docker-in-Docker и отправка в Container Registry. Отдельная стадия image после тестов. Образ получает тег короткого хеша коммита, чтобы было понятно, из какой версии он собран.

Для статического раннера подняла постоянно работающий gitlab-runner с Docker executor. Для динамического создала локальный одноузловой кластер kind (Kubernetes v1.36.1) и установила GitLab Runner официальным Helm-чартом 0.82.0 (Runner 18.5.0), concurrent = 2. Проектные раннеры создала через API GitLab под тестовым владельцем проекта, по одному тегу на каждый, untagged jobs отключены. Регистрационные токены лежат в локальных файлах, не в репозитории. В PowerShell-скриптах регистрация автоматизирована; отдельный kubeconfig нужен, чтобы не менять существующие Kubernetes-контексты.

Первый запуск пайплайна (#1) ещё не был полностью удачным. unit и smoke на динамическом раннере прошли, а lint на статическом упал из-за invalid volume specification. Оказалось, что на Windows сертификат был смонтирован путём D:\..., а Linux-контейнер Docker Runner воспринял двоеточие диска как часть синтаксиса volume.

![Первый пайплайн, ошибка lint](screenshots/pipeline-first-failed.png)

Исправила это: публичный сертификат копируется init-контейнером в отдельный именованный Docker volume. В задания монтируется уже Docker volume, а не Windows-путь. Там же хранится сертификат для обращения к registry на порту 5050. Перезапустила статический раннер и проверила регистрацию.

На втором запуске (#2, коммит e22bf764) три тестовые задачи действительно пошли одновременно.

![Три тестовые задачи в работе](screenshots/pipeline-running.png)

В namespace runners через kubectl в момент выполнения были видны два отдельных пода заданий (concurrent-0 и concurrent-1), оба Running и 2/2 Ready. Кроме них — один постоянно работающий менеджер раннера.

![Реальный вывод kubectl во время параллельных задач](screenshots/kind-parallel-proof.png)

[Исходный вывод kubectl](screenshots/kind-parallel-proof.txt).

После завершения заданий поды исчезли, остался менеджер Kubernetes runner, а контейнер статического раннера по-прежнему работал.

![Вывод kubectl после завершения заданий](screenshots/kind-after-proof.png)

Пайплайн #2 завершился успешно за 58 секунд. Все четыре задачи зелёные; lint и publish выполнял lab5-static, unit и smoke — lab5-dynamic. [Фактические переходы состояний заданий и имена раннеров](screenshots/gitlab-pipeline-observations.txt).

![Финальный результат, Passed](screenshots/pipeline-final.png)

![lint: Docker executor, тег static](screenshots/gitlab-static-job.png)

![unit: Kubernetes executor, тег dynamic](screenshots/gitlab-dynamic-job.png)

Образ реально опубликован во встроенном Container Registry: в API GitLab вернулся репозиторий demo/ict-lab5-service и тег e22bf764, совпадающий с хешем коммита. [Результат проверки Registry](screenshots/registry-tags.txt).

![Опубликованный тег e22bf764](screenshots/gitlab-registry.png)

На практике статический раннер полезен для коротких повторяющихся задач и сборки образов — не приходится ждать создания пода. Динамический лучше подходит для нескольких независимых тестов: каждый запуск получает своё окружение, задания могут выполняться одновременно, а после завершения их поды удаляются. Менеджер раннера при этом остаётся в кластере, то есть он не исчезает целиком. Мне особенно наглядно было увидеть это именно в kubectl.

## Часть 4. Мониторинг

Выбрала nginx, потому что это точка входа. Если nginx недоступен, пользователю не поможет даже работающий GitLab. Nginx-exporter собирает метрики stub_status, Prometheus опрашивает его каждые 5 секунд, Grafana поднимает дашборд через provisioning. Дашборд открыла на реально работающем GitLab; метрика nginx_up = 1, активные соединения и частота запросов видны, принятые и обработанные соединения не расходятся.

![Дашборд nginx в Grafana на полном стенде](screenshots/grafana-nginx-full.png)

Три метрики, на которые поставила бы алерты:
1. nginx_up — если 0, nginx или сбор его метрик недоступен. Отдельно проверять up{job="nginx"} самого экспортера.
2. nginx_connections_active — при длительном росте относительно обычной нагрузки стоит проверить почему соединений так много: нагрузка либо медленные ответы.
3. nginx_connections_accepted - nginx_connections_handled — если разница растёт, соединения принимаются, но не все обрабатываются. Возможно, не хватает worker_connections; для алерта лучше смотреть увеличение разницы за интервал, а не просто накопленное значение.

Это метрики stub_status. Кодов HTTP 4xx/5xx среди них нет, для них нужен сбор логов. Здесь я выбрала метрики и обосновала их, отдельные алерты не запускала.

## Как воспроизвести

Требуется Docker Compose, Python 3, OpenSSL, kind, Helm и kubectl. В моём случае Docker/WSL2 ограничен 8 ГБ, GitLab CE работает в облегчённом режиме. Локальные имена должны разрешаться в 127.0.0.1: gitlab.lab.test, sso.lab.test, grafana.lab.test. Я направила их на localhost в отдельном тестовом браузере, системный hosts не изменяла. Для ручной демонстрации можно задать их в hosts. Самоподписанные сертификаты предназначены только для этого локального стенда.

```powershell
py -3 prepare.py
docker compose config --quiet
docker compose up -d
docker compose ps
```

Дождаться GitLab healthy (первый запуск занял несколько минут). GitLab: https://gitlab.lab.test, Keycloak: https://sso.lab.test:8443, Grafana: http://grafana.lab.test:3000. Войти через Keycloak под локальным demo. Не публиковать стенд в интернет.

Создать приватный проект с файлами service/ и двумя проектными раннерами с тегами static и dynamic. Сохранить выданные GitLab токены в local/static-runner.token и local/dynamic-runner.token. Для Windows предусмотрены скрипты register-static.ps1 и register-dynamic.ps1; для WSL — .sh. В PowerShell-версии kind v0.32.0 и Helm находятся в local/tools (официальные бинарники, перед использованием проверены SHA-256). Поднять раннеры и запустить pipeline:

```powershell
.\register-static.ps1
.\register-dynamic.ps1
kubectl --kubeconfig local/kind-kubeconfig.yaml -n runners get pods -w
```

## Вывод

Лаба заняла много времени из-за памяти и сертификатов, но на повторном запуске все части в итоге получилось довести до работающего состояния. Я разобралась, что Keycloak не хранится внутри GitLab или Grafana, а служит для доверенной проверки личности, что nginx может одновременно проксировать запросы и ограничивать доступ, и почему задания на статическом и динамическом раннерах выгодно распределять по их природе. И наконец пайплайн весь зелёный))

Источники: [задание преподавателя](https://github.com/KeladKaal/ict-administration/blob/main-rus/lecture-6-gitlab-nginx-access/lab.md), [GitLab при ограниченной памяти](https://docs.gitlab.com/omnibus/settings/memory_constrained_envs/), [GitLab OIDC](https://docs.gitlab.com/administration/auth/oidc/), [TLS Keycloak](https://www.keycloak.org/server/enabletls), [Grafana OAuth](https://grafana.com/docs/grafana/latest/setup-grafana/configure-access/configure-authentication/generic-oauth/), [GitLab Runner Helm](https://docs.gitlab.com/runner/install/kubernetes/).

Конфигурация, диагностика и проверка выполнены с помощью ИИ на локальном учебном стенде. Скриншоты и выводы взяты из реального запуска 23 декабря.

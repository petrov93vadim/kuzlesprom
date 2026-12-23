# Публикация kuzlesprom.ru в Yandex Compute Cloud (регион ru-central1)

Как перенести статический сайт `dist/` и сервер заявок `backend/` на виртуальную машину в России.

## 1. Виртуальная машина

> [!IMPORTANT]
> Не используйте прерываемые ВМ (`--preemptible`): они выключаются раз в сутки, и заявки в это время не принимаются. База заявок хранится на диске ВМ в РФ.

```bash
yc compute instance create \
  --name kuzlesprom-vm \
  --zone ru-central1-a \
  --platform standard-v3 \
  --cores 2 --memory 2 --core-fraction 50 \
  --create-boot-disk image-folder-id=standard-images,image-family=ubuntu-2404-lts,size=20,type=network-ssd \
  --network-interface subnet-name=default-ru-central1-a,nat-ip-version=ipv4,security-group-ids=<ID_ГРУППЫ_БЕЗОПАСНОСТИ> \
  --ssh-key ~/.ssh/id_ed25519.pub
```

## 2. Группа безопасности

> [!WARNING]
> В Yandex Cloud исходящий порт 25 закрыт. Письма отделу продаж отправляются через SMTP SSL на порт 465 (`smtp.yandex.ru`).

| Направление | Протокол | Порт | Адреса | Назначение |
|---|---|---|---|---|
| Входящий | TCP | 22 | IP администратора /32 | SSH |
| Входящий | TCP | 80 | 0.0.0.0/0 | HTTP и проверка Let's Encrypt |
| Входящий | TCP | 443 | 0.0.0.0/0 | HTTPS |
| Исходящий | TCP | 443 | 0.0.0.0/0 | обновления, Certbot, оповещения |
| Исходящий | TCP | 465, 587 | 0.0.0.0/0 | почта `smtp.yandex.ru` |
| Исходящий | TCP/UDP | 53 | 0.0.0.0/0 | DNS |

## 3. DNS и почта

1. В DNS домена `kuzlesprom.ru` создайте A-записи `@` и `www` на публичный IP ВМ.
2. Создайте почтовый ящик **info@kuzlesprom.ru** (например, Яндекс 360 для бизнеса), добавьте MX/SPF/DKIM-записи и выпустите пароль приложения для SMTP.

## 4. Установка

На своём компьютере:

```bash
python -B tools/build_site.py
python -B tools/verify_compliance.py
python -B tools/test_yc_backend.py
rsync -avz --exclude '.git' --exclude '__pycache__' ./ ubuntu@<IP_ВМ>:~/klpx-src/
ssh ubuntu@<IP_ВМ> "sudo bash ~/klpx-src/deploy/yc/setup_yc_vm.sh ~/klpx-src"
```

На ВМ впишите пароль SMTP и при необходимости настройки чата:

```bash
sudo nano /etc/klpx/klpx.env
sudo systemctl restart klpx-api.service
systemctl status klpx-api.service klpx-resend.timer
```

## 5. Сертификат HTTPS

```bash
sudo certbot --nginx -d kuzlesprom.ru -d www.kuzlesprom.ru
```

После выпуска сертификата добавьте в блок `listen 443` заголовок `Strict-Transport-Security "max-age=31536000"`.

## 6. Обслуживание

Повторная отправка неотправленных уведомлений выполняется автоматически каждые 10 минут (`klpx-resend.timer`). Вручную:

```bash
sudo -u klpx /opt/klpx/venv/bin/python /opt/klpx/backend/resend_pending.py
```

Выгрузка журнала согласий (152-ФЗ):

```bash
sudo -u klpx /opt/klpx/venv/bin/python /opt/klpx/backend/export_consents.py \
  --db /var/lib/klpx/klpx_leads.sqlite3 --out /var/lib/klpx/consents_$(date +%F).csv
```

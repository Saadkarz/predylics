# Esquisse de l'hébergement sur Google Cloud. Elle est validée par le pipeline mais n'a pas été déployée.

terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.0"
    }
  }
}

variable "project" {
  description = "Identifiant du projet Google Cloud"
  type        = string
}

variable "region" {
  type    = string
  default = "europe-west1"
}

variable "image" {
  description = "Image de l'application, par exemple europe-west1-docker.pkg.dev/PROJET/predylics/app:TAG"
  type        = string
}

variable "piolet_phone_number_id" {
  description = "Identifiant Meta du numéro WhatsApp de PIOLET"
  type        = string
}

variable "gemini_models" {
  type    = string
  default = "gemini-flash-lite-latest,gemini-3.5-flash-lite"
}

provider "google" {
  project = var.project
  region  = var.region
}

locals {
  secrets = toset(["GEMINI_API_KEY", "META_ACCESS_TOKEN", "META_APP_SECRET", "META_VERIFY_TOKEN"])
}

# Identité d'exécution : elle n'a que les droits donnés plus bas.
resource "google_service_account" "app" {
  account_id   = "predylics-app"
  display_name = "Application WhatsApp"
}

# Terraform crée les secrets vides. Leur valeur est ajoutée à la main pour ne pas finir dans l'état.
resource "google_secret_manager_secret" "app" {
  for_each  = local.secrets
  secret_id = each.key
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "app" {
  for_each  = google_secret_manager_secret.app
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.app.member
}

resource "google_cloud_run_v2_service" "app" {
  name     = "predylics"
  location = var.region

  template {
    service_account = google_service_account.app.email

    # Une seule instance, toujours active : les messages sont traités après la réponse à Meta.
    scaling {
      min_instance_count = 1
      max_instance_count = 1
    }

    containers {
      image = var.image

      resources {
        limits   = { cpu = "1", memory = "512Mi" }
        cpu_idle = false
      }

      env {
        name  = "PIOLET_PHONE_NUMBER_ID"
        value = var.piolet_phone_number_id
      }
      env {
        name  = "GEMINI_MODELS"
        value = var.gemini_models
      }
      dynamic "env" {
        for_each = local.secrets
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.app[env.key].secret_id
              version = "latest"
            }
          }
        }
      }
    }
  }

  # Le pipeline met à jour l'image à chaque livraison.
  lifecycle {
    ignore_changes = [template[0].containers[0].image]
  }

  depends_on = [google_secret_manager_secret_iam_member.app]
}

# Meta appelle le webhook sans compte Google. L'application vérifie la signature de chaque requête.
resource "google_cloud_run_v2_service_iam_member" "public" {
  name     = google_cloud_run_v2_service.app.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# Autres ressources nécessaires avant une mise en production :
#
# - google_artifact_registry_repository : stocke l'image. À créer avant le service Cloud Run.
# - google_sql_database_instance : remplace les fichiers SQLite, perdus à chaque redémarrage de
#   Cloud Run. Le compte de service reçoit roles/cloudsql.client. Le code devra être adapté.
# - google_storage_bucket : garde config.ini, les ordonnances et les résultats reçus. Le compte de
#   service y accède, et le bucket est monté dans le conteneur.
# - google_cloud_tasks_queue : garde les messages en attente si l'application redémarre. Elle
#   permettrait aussi d'utiliser plusieurs instances.
# - google_iam_workload_identity_pool : laisse GitHub Actions livrer sans clé de service.

output "webhook_url" {
  value = "${google_cloud_run_v2_service.app.uri}/webhook"
}

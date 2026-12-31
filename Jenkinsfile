#!/usr/scripts/env groovy

@Library('cloudbees-shared-lib') _

def dockerImage = "bitswarm/zeitgeister"
def imageTagDefault = env.TAG_NAME ?: 'latest'
def imageTag = params.IMAGE_TAG ?: imageTagDefault
def sourceImages = [] // set in docker build stage

pipeline {
  agent { kubernetes { inheritFrom 'docker-amd64' } }
  parameters {
    string name: 'IMAGE_TAG', defaultValue: imageTagDefault, description: 'Tag for the built Docker image, leave empty to use UPSTREAM_TAG'
  }
  options {
    buildDiscarder logRotator(daysToKeepStr: '5', numToKeepStr: '5', removeLastBuild: true)
    durabilityHint 'PERFORMANCE_OPTIMIZED'
    disableConcurrentBuilds()
  }
  stages {
    stage("Init") {
      steps {
        buildName "#${env.BUILD_NUMBER} - ${imageTag}"
      }
    }
    stage("Docker") {
      stages {
        stage("Buildx Build") {
          steps {
            script {
              docker.withRegistry('https://index.docker.io/v1/', 'DOCKERHUB_BITSWARM_USER') {
                sourceImages = dockerBuilder.dockerBuildMultiarchBuild(dockerImage, ndstep.gitCommitHash())
              }
            }
          }
        }
        stage("Buildx Manifest") {
          steps {
            script {
              docker.withRegistry('https://index.docker.io/v1/', 'DOCKERHUB_BITSWARM_USER') {
                def tags = dockerBuilder.getBuildImageTags(imageTag).collect { "${dockerImage}:${it}" }
                dockerBuilder.dockerBuildxImagetoolsCreate(tags, sourceImages)
              }
            }
          }
        }
      }
    }
  }
}

// vim: ft=groovy

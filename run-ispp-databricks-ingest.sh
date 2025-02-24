#!/bin/bash
# This script pulls down and runs the latest container image
# from the Gitlab image repository. Call this in a cronjob.
#
# Prerequisites:
# 1) An authfile with permission to pull the image must 
#    exist at ~/authfiles/ispp-databricks-ingest-auth.json 
# 2) The fernet key file must exist at ~/.fernet_key.
#
# Usage: in dev environment, an argument must be supplied with
# the tag name of the container to run. The tag will be the same
# or similar to the branch the container is based on. In val
# and prod, no argument is required.

case $HOSTNAME in
    uw2c-dataexe-d)
        if [ $# -eq 0 ]; then
            echo "Error: must provide a tag name for the container to run when running in dev environment."
            echo "Usage: $0 <tag-name>"
            exit 1
        fi
        ENVIRONMENT="dev"
        TAG="$1"
        ;;
    uw2c-dataexe-v)
        ENVIRONMENT="test"
        TAG="staging"
        ;;
    uw2c-dataexe-p)
        ENVIRONMENT="prod"
        TAG="main"
        ;;
    *)
        echo "Unknown hostname: $HOSTNAME"
        exit 1
        ;;
esac

podman run --pull=always \
--rm \
--authfile ~/auth.json \
--name ispp-databricks-ingest \
--network host \
--mount type=bind,source=/home/svc.rsvc@beigenecorp.net/.fernet_key,target=/.fernet_key  \
-v /mnt/usrfiles:/mnt/usrfiles:rw \
--userns=keep-id \
--group-add keep-groups \
gitlab-ea.beigenecorp.net:5050/dsoe_si/ispp-databricks-ingestion:$TAG --log=INFO $ENVIRONMENT

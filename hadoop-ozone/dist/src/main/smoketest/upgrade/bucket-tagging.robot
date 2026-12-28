# Licensed to the Apache Software Foundation (ASF) under one or more
# contributor license agreements.  See the NOTICE file distributed with
# this work for additional information regarding copyright ownership.
# The ASF licenses this file to You under the Apache License, Version 2.0
# (the "License"); you may not use this file except in compliance with
# the License.  You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

*** Settings ***
Documentation       Experiment: write a bucket tagging request before finalization, then downgrade
Library             OperatingSystem
Library             BuiltIn
Resource            ../commonlib.robot
Resource            ../s3/commonawslib.robot
Suite Setup         Kinit test user     testuser     testuser.keytab
Test Timeout        5 minutes

*** Test Cases ***
Put bucket tagging before finalization
    [setup]             Setup v4 headers
                        Execute AWSS3ApiCli    put-bucket-tagging --bucket ${PREFIX}-bucket --tagging '{"TagSet": [{ "Key": "exp-key", "Value": "exp-value" }]}'
    ${result} =         Execute AWSS3ApiCli    get-bucket-tagging --bucket ${PREFIX}-bucket
                        Should contain    ${result}    exp-key

/* The codec structs of the two services, made with the generated CODEC macros over the functions of payload.h (generator.md 12.11).
   Include after the two service headers. The host program gets a copy of this file with its prefixes (h_thermo_link, h_device_link). */
static const thermo_link_codecs g_thermo_codecs = {
    .struct_size = sizeof(thermo_link_codecs),
    .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .publish_reading_request = THERMO_LINK_PUBLISH_READING_REQUEST_CODEC(acme_thermo_v1_PublishReadingRequest_enc, acme_thermo_v1_PublishReadingRequest_dec),
    .configure_reporting_request = THERMO_LINK_CONFIGURE_REPORTING_REQUEST_CODEC(acme_thermo_v1_ConfigureReportingRequest_enc, acme_thermo_v1_ConfigureReportingRequest_dec),
    .configure_reporting_response = THERMO_LINK_CONFIGURE_REPORTING_RESPONSE_CODEC(acme_thermo_v1_ConfigureReportingResponse_enc, acme_thermo_v1_ConfigureReportingResponse_dec),
    .replay_readings_request = THERMO_LINK_REPLAY_READINGS_REQUEST_CODEC(acme_thermo_v1_ReplayReadingsRequest_enc, acme_thermo_v1_ReplayReadingsRequest_dec),
    .replay_readings_response = THERMO_LINK_REPLAY_READINGS_RESPONSE_CODEC(acme_thermo_v1_ReplayReadingsResponse_enc, acme_thermo_v1_ReplayReadingsResponse_dec),
};
static const device_link_codecs g_device_codecs = {
    .struct_size = sizeof(device_link_codecs),
    .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .report_uptime_request = DEVICE_LINK_REPORT_UPTIME_REQUEST_CODEC(acme_thermo_v1_ReportUptimeRequest_enc, acme_thermo_v1_ReportUptimeRequest_dec),
    .report_uptime_response = DEVICE_LINK_REPORT_UPTIME_RESPONSE_CODEC(acme_thermo_v1_ReportUptimeResponse_enc, acme_thermo_v1_ReportUptimeResponse_dec),
};

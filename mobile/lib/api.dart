import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

class ApiException implements Exception {
  ApiException(this.message, [this.status = 0]);

  final String message;
  final int status;

  @override
  String toString() => message;
}

class ApiClient {
  ApiClient({required this.baseUrl, this.onSessionExpired, this.onTokensChanged});

  final String baseUrl;
  void Function()? onSessionExpired;
  void Function(String access, String? refresh)? onTokensChanged;

  String? access;
  String? refresh;

  final http.Client _client = http.Client();

  Future<dynamic> get(String path, {Map<String, String>? query}) =>
      request('GET', path, query: query);

  Future<dynamic> post(String path, {Map<String, dynamic>? body, bool auth = true}) =>
      request('POST', path, body: body, auth: auth);

  Future<dynamic> request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    Map<String, String>? query,
    bool auth = true,
    bool retry = true,
  }) async {
    final uri = Uri.parse('$baseUrl$path').replace(queryParameters: query);
    final headers = <String, String>{
      'Accept': 'application/json',
      'Content-Type': 'application/json; charset=utf-8',
    };
    if (auth && access != null) {
      headers['Authorization'] = 'Bearer $access';
    }

    final httpRequest = http.Request(method, uri)..headers.addAll(headers);
    if (body != null) {
      httpRequest.body = jsonEncode(body);
    }

    http.Response response;
    try {
      final streamed = await _client.send(httpRequest).timeout(const Duration(seconds: 20));
      response = await http.Response.fromStream(streamed);
    } on TimeoutException {
      throw ApiException('Server did not answer in time');
    } catch (error) {
      throw ApiException('Network error: $error');
    }

    if (response.statusCode == 401 && auth && retry && refresh != null) {
      final refreshed = await _refreshTokens();
      if (refreshed) {
        return request(method, path, body: body, query: query, auth: auth, retry: false);
      }
      onSessionExpired?.call();
      throw ApiException('Session expired', 401);
    }

    dynamic decoded;
    final text = utf8.decode(response.bodyBytes);
    try {
      decoded = text.isEmpty ? null : jsonDecode(text);
    } catch (_) {
      decoded = text;
    }

    if (response.statusCode >= 400) {
      throw ApiException(_extractMessage(decoded), response.statusCode);
    }
    return decoded;
  }

  Future<bool> _refreshTokens() async {
    try {
      final response = await _client
          .post(
            Uri.parse('$baseUrl/auth/refresh/'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'refresh': refresh}),
          )
          .timeout(const Duration(seconds: 15));
      if (response.statusCode != 200) return false;
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      access = data['access']?.toString();
      if (data['refresh'] != null) {
        refresh = data['refresh'].toString();
      }
      if (access != null) {
        onTokensChanged?.call(access!, refresh);
      }
      return access != null;
    } catch (_) {
      return false;
    }
  }

  String _extractMessage(dynamic decoded) {
    if (decoded is Map) {
      final detail = decoded['detail'];
      if (detail != null) return detail.toString();
      final fields = decoded['fields'];
      if (fields is Map && fields.isNotEmpty) {
        final first = fields.values.first;
        return first is List && first.isNotEmpty ? first.first.toString() : first.toString();
      }
      for (final entry in decoded.entries) {
        final value = entry.value;
        if (value is List && value.isNotEmpty) return '${entry.key}: ${value.first}';
        if (value is String) return value;
      }
      return 'Request failed';
    }
    if (decoded is String && decoded.isNotEmpty) return decoded;
    return 'Request failed';
  }
}
